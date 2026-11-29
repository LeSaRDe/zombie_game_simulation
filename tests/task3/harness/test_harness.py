"""Eight harness families, qualified independently of any product adapter."""
import ast,copy,hashlib,json,math,os,tempfile,unittest
from pathlib import Path
from tests.assertions import ContractFailure,assert_check
from tests.task3.assertions import assertion,evaluate,artifact_files,finite_json
from tests.task3.oracles import math as ref
from tests.task3.spec.common import case,check
from tests.task3.suite import ROOT,audit,catalog,select_cases
from tests.task3.run_acceptance import run_one,exit_code,verify_sources,finalize,verify_evidence,report_for,main

MUTATIONS=[]

class Harness(unittest.TestCase):
    def setUp(self):
        root=os.environ.get('TASK3_HARNESS_ARTIFACT_ROOT')
        if root:
            self.directory=Path(root)/self._testMethodName;self.directory.mkdir(parents=True,exist_ok=False)
        else:
            self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.directory=Path(self.temp.name)
        self.serial=0
    def location(self):
        self.serial+=1;return self.directory/str(self.serial)
    def fixture(self,operation='harness.echo'):
        return case('T3-HARNESS-003',operation,{'value':7},[check('/result/value',7)])
    def run_double(self,name,fixture=None,**kwargs):
        return run_one(fixture or self.fixture(),'tests.task3.harness.doubles:'+name,self.location(),allow_harness_double=True,**kwargs)

    def test_harness_001_audit_and_source_drift(self):
        cases=catalog();self.assertEqual(audit(cases)['matrix_families'],116)
        for mutation in ['duplicate','unknown','empty','operator']:
            broken=copy.deepcopy(cases)
            if mutation=='duplicate':broken.append(broken[0])
            if mutation=='unknown':broken[0]['requirements']=['NOT_A_REQUIREMENT']
            if mutation=='empty':broken[0]['checks']=[];broken[0]['postchecks']=[]
            if mutation=='operator':broken[0]['checks'][0]['op']='trust_me'
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):audit(broken)
        with self.assertRaises(ValueError):select_cases(cases,['cpu-core'],['absent'])
        with self.assertRaises(ValueError):select_cases(cases,['nonexistent'])
        pin=json.loads((ROOT/'tests/task3/source_manifest.json').read_text())
        key=next(iter(pin['files']));pin['files'][key]='0'*64
        with self.assertRaises(ValueError):verify_sources(pin)
        MUTATIONS.append({'mutant':'source_pin_changed','case':'T3-HARNESS-001','detected':True})
        self.assertGreater(verify_sources(),0)

    def test_harness_002_strict_evidence(self):
        bad=[({},check('/result/rows/*/value',0,'sum_eq')),
             ({'result':{'rows':[]}},check('/result/rows/*/value',0,'all_eq')),
             ({'result':{}},check('/result/required',1)),
             ({'result':{'count':True}},check('/result/count',1,'numeric_eq')),
             ({'result':{'count':float('nan')}},check('/result/count',0,'approx'))]
        for index,(data,spec) in enumerate(bad):
            with self.subTest(spec=spec),self.assertRaises(ContractFailure):assertion(data,spec)
            MUTATIONS.append({'mutant':['missing_parent','empty_wildcard','missing_field','boolean_numeric_count','nonfinite_number'][index],'case':'T3-HARNESS-002','detected':True})
        for data in [{'artifacts':[{}]},{'artifacts':[]},{'artifacts':[{'path':'../outside','sha256':'x','size_bytes':0}]}]:
            with self.assertRaises(ContractFailure):artifact_files(data,self.directory)
        with self.assertRaises(ContractFailure):finite_json({'result':[float('inf')]})
        evaluate(self.fixture(),{'result':{'value':7}},self.directory)
        with self.assertRaises(ContractFailure):evaluate(self.fixture(),{'passed':True},self.directory)

    def test_harness_003_binding_status(self):
        rows=[]
        for factory in [None,'missing_task3_adapter:factory','malformed','tests.task3.harness.doubles:no_such_factory','tests.task3.harness.doubles:factory_error']:
            row=run_one(self.fixture(),factory,self.location());rows.append(row)
            self.assertEqual(row['status'],'NOT_RUN');self.assertIn('error',row)
        self.assertEqual(exit_code(rows),2)
        unsupported=self.run_double('unsupported');self.assertEqual(unsupported['status'],'ERROR');self.assertEqual(exit_code([unsupported]),1)
        fake=run_one(self.fixture('model.actual'), 'tests.task3.harness.doubles:echo',self.location())
        self.assertEqual(fake['status'],'ERROR');self.assertIn('test doubles',fake['error'])
        good=self.run_double('echo');self.assertEqual(good['status'],'PASS');self.assertEqual(exit_code([good]),0)
        self.assertEqual(exit_code([good,rows[0]]),1);self.assertEqual(exit_code([]),1)

    def test_harness_004_process_failure_and_containment(self):
        expected={'exception':'ERROR','cleanup':'ERROR','passflag':'FAIL','nonfinite':'ERROR','hang':'TIMEOUT','leak':'ERROR'}
        for mode,status in expected.items():
            with self.subTest(mode=mode):
                receipt=self.run_double(mode,timeout=.4 if mode=='hang' else 5)
                self.assertEqual(receipt['status'],status);self.assertEqual(exit_code([receipt]),1)
                self.assertIn('error',receipt)
                if mode=='leak':self.assertIn('leaked',receipt['error'])
                MUTATIONS.append({'mutant':'child_'+mode,'case':'T3-HARNESS-004','detected':True})

    def test_harness_005_named_mutations(self):
        # Each entry first proves the correct evidence passes its actual frozen
        # acceptance assertion; then changes a single selected outcome.
        table=[
          ('critic_feature_leak','T3-OBS-002.agents','/result/actor_before',{'actor_before':[0,1],'actor_after':[0,1]},'actor_after',[0,99]),
          ('ablation_signal_survives','T3-EMERGE-006','/result/actor_signals',{'actor_signals':[]},'actor_signals',['hidden_fact']),
          ('padding_probability','T3-ACT-007','/result/padded_probability',{'padded_probability':0},'padded_probability',.01),
          ('candidate_index_other_intent','T3-ACT-007','/result/rollout_intents',{'rollout_intents':['move'],'replay_intents':['move']},'replay_intents',['bite']),
          ('negative_advantage_clip','T3-OPT-002.1','/result/actor_loss',{'actor_loss':1.6},'actor_loss',1.4),
          ('gradient_sign','T3-OPT-003','/result/new_gradient/0',{'new_gradient':[-1,1]},'new_gradient',[1,-1]),
          ('fixed_step_trace_discount','T3-TIME-003.terminal','/result/advantages/0',{'advantages':[2.45,2.7,2.4]},'advantages',[2.75,3.3,2.4]),
          ('team_reward_per_actor','T3-TIME-007','/result/reward_one',{'reward_one':.8,'reward_eight':.8},'reward_eight',6.4),
          ('human_bootstraps_zombie','T3-TIME-006.conversion','/result/individual_bootstrap',{'individual_bootstrap':0},'individual_bootstrap',.7),
          ('team_ends_at_death','T3-TIME-005','/result/Human',{'Human':17/30},'Human',2/15),
          ('early_policy_update','T3-COLLECT-006','/result/early_weight_updates',{'early_weight_updates':[]},'early_weight_updates',[4]),
          ('tail_minibatch_lost','T3-OPT-006','/result/loss_row_count',{'loss_row_count':5},'loss_row_count',4),
          ('test_metric_selection','T3-TUNE-002.ranking','/result/selected',{'selected':'B'},'selected','A'),
          ('failed_seed_disappears','T3-EVAL-008','/result/failed_seeds',{'failed_seeds':[2]},'failed_seeds',[]),
          ('test_baseline_selection','T3-TUNE-011','/result/selected_baseline',{'selected_baseline':'B'},'selected_baseline','A'),
          ('agent_rows_as_replicates','T3-EVAL-005','/result/independent_worlds',{'independent_worlds':2},'independent_worlds',30),
          ('weights_changed','T3-EVAL-001','/result/weights_before',{'weights_before':'abc','weights_after':'abc'},'weights_after','def'),
          ('normalizer_changed','T3-EVAL-001','/result/normalizer_before',{'normalizer_before':'abc','normalizer_after':'abc'},'normalizer_after','def'),
          ('missing_shard_accepted','T3-ARTIFACT-002.shard','/result/error_category',{'error_category':'artifact_mismatch'},'error_category',None),
          ('conversion_memory_carried','T3-COLLECT-003.Human','/result/new_hidden',{'new_hidden':[0.]*128},'new_hidden',[.25]*128),
          ('zero_population_false_terminal','T3-COLLECT-004','/result/world_end',{'world_end':5},'world_end',1),
          ('simultaneous_treatment_priority','T3-COLLECT-005.3','/result/episode_outcome',{'episode_outcome':'CONVERTED'},'episode_outcome','CURED'),
          ('boolean_count','T3-RESOURCE-003.preflight','/result/launches',{'launches':0},'launches',False),
        ]
        byid={c['id']:c for c in catalog()}
        for name,cid,path,good,key,bad in table:
            with self.subTest(mutant=name):
                spec=next(s for s in byid[cid]['checks'] if s['path']==path)
                assertion({'result':good},spec)
                mutated=copy.deepcopy(good);mutated[key]=bad
                detected=False
                try:assertion({'result':mutated},spec)
                except ContractFailure:detected=True
                MUTATIONS.append({'mutant':name,'case':cid,'assertion_path':path,'detected':detected})
                self.assertTrue(detected)

    def test_harness_006_request_and_oracle_boundary(self):
        fixture=self.fixture('harness.request')
        fixture['checks']=[check('/result/request',fixture['request']),check('/result/context_keys',['output_dir','schema','seed_namespace']),check('/result/oracle_modules',[])]
        receipt=self.run_double('request',fixture);self.assertEqual(receipt['status'],'PASS')
        files=list((ROOT/'tests/task3/oracles').glob('*.py'))+list((ROOT/'tests/task3/spec').glob('*.py'))
        imports=[]
        for path in files:
            tree=ast.parse(path.read_text())
            for node in ast.walk(tree):
                if isinstance(node,ast.Import):imports.extend(alias.name for alias in node.names)
                elif isinstance(node,ast.ImportFrom):imports.append(node.module or '')
        self.assertFalse([name for name in imports if name.startswith(('zombie_sim','torch','numpy'))])
        for c in catalog():
            self.assertEqual(set(c['request']),{'schema','operation','inputs'})
            self.assertNotIn('checks',c['request']);self.assertNotIn('expected',c['request'])

    def test_harness_007_durable_evidence(self):
        root=self.location();root.mkdir();(root/'raw.json').write_text('{"value":7}\n')
        finalize(root,{'status':'PASS'});self.assertEqual(verify_evidence(root),2)
        (root/'raw.json').unlink()
        with self.assertRaises(ValueError):verify_evidence(root)
        MUTATIONS.append({'mutant':'raw_evidence_deleted','case':'T3-HARNESS-007','detected':True})
        (root/'raw.json').write_text('corrupt')
        with self.assertRaises(ValueError):verify_evidence(root)
        MUTATIONS.append({'mutant':'raw_evidence_hash_changed','case':'T3-HARNESS-007','detected':True})
        uncommitted=self.location();uncommitted.mkdir();(uncommitted/'report.json').write_text('{}')
        with self.assertRaises(ValueError):verify_evidence(uncommitted)
        (root/'COMMITTED').write_text('0'*64)
        with self.assertRaises(ValueError):verify_evidence(root)
        self.assertEqual(main(['--output',str(root)]),1)

    def test_harness_008_scope_honesty(self):
        cases=catalog();selected=select_cases(cases,['cpu-core'])
        report=report_for(cases,selected,[{'status':'PASS'} for _ in selected],None)
        self.assertEqual(report['exit_code'],0)
        self.assertEqual(report['scope'],'partial selected scope')
        self.assertIn('scale',report['omitted_profiles']);self.assertIn('browser',report['omitted_profiles'])
        for key in ['full_product_qualified','learned_capability_qualified','scientific_emergence_qualified']:self.assertFalse(report[key])


class NumericOracles(unittest.TestCase):
    def test_population_and_competition(self):
        result=ref.population([{'start':0,'end':2,'Human':2,'Zombie':1},{'start':2,'end':10,'Human':1,'Zombie':1}],n0=3,horizon=10,q=.25)
        self.assertAlmostEqual(result['cohort']['Human'],17/30);self.assertAlmostEqual(result['cohort']['Zombie'],.5)
        self.assertAlmostEqual(result['competition']['Human'],53/120)
        with self.assertRaises(ValueError):ref.population([{'start':0,'end':1,'Human':2,'Zombie':2}],n0=3,horizon=1)
    def test_interval_partition(self):
        beta=math.log(2);whole=ref.interval_reward(2,2,beta,[{'id':'e','offset':1,'value':4}])
        first=ref.interval_reward(2,1,beta,[]);last=ref.interval_reward(2,1,beta,[{'id':'e','offset':0,'value':4}])
        self.assertAlmostEqual(whole,first+math.exp(-beta)*last)
        self.assertAlmostEqual(whole,1.5/math.log(2)+2)
        self.assertEqual(ref.interval_reward(2,2,0,[{'id':'e','offset':1,'value':4}]),8)
        with self.assertRaises(ValueError):ref.interval_reward(1,1,0,[{'id':'e','offset':1,'value':4}]*2)
    def test_duration_gae(self):
        got=ref.gae([1,2,3],[.4,.5,.6],[1,2,1],tau=1/math.log(2))
        for a,b in zip(got['advantages'],[2.45,2.7,2.4]):self.assertAlmostEqual(a,b)
        for a,b in zip(got['targets'],[2.85,3.2,3.]):self.assertAlmostEqual(a,b)
        with self.assertRaises(ValueError):ref.gae([1],[0],[0])
    def test_probability_and_surrogate(self):
        p=ref.categorical([math.log(2),math.log(3),100],[1,1,0])['probabilities']
        self.assertEqual(p[2],0);self.assertAlmostEqual(p[0],.4);self.assertAlmostEqual(sum(p),1)
        self.assertAlmostEqual(ref.surrogate(.7,-2),-1.6);self.assertAlmostEqual(ref.surrogate(1.3,-2),-2.6)
        self.assertAlmostEqual(ref.kl([.5,.5],[.5,.5]),0)
        self.assertAlmostEqual(ref.kl([.25,.75],[.5,.5]),.25*math.log(.5)+.75*math.log(1.5))
    def test_normalization_quantile_gates(self):
        self.assertEqual(ref.combined_advantages([1],[2])['normalized'],[0])
        got=ref.combined_advantages([1,3],[3,1]);self.assertEqual(got['mixed'],[2.5,1.5])
        self.assertAlmostEqual(got['normalized'][0],1,places=7)
        self.assertEqual(ref.quantile([3,0,2,1],.25),.75)
        self.assertFalse(ref.capability(.1,0,0)['qualified']);self.assertTrue(ref.capability(.05,.001,.05)['qualified'])
    def test_scalar_rejection(self):
        for bad in [True,False,None,float('nan'),float('inf'),'1/0']:
            with self.subTest(value=str(bad)),self.assertRaises((ValueError,ZeroDivisionError,OverflowError)):ref.finite(bad)

if __name__=='__main__':unittest.main()
