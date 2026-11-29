"""Bindings to actual analysis/selection APIs; never imports fixture expectations."""
from copy import deepcopy
from pathlib import Path
from collections import Counter
import json,math,os


def report(scores,survival=1,*,family='declared',opponent='fixed'):
    from zombie_sim.marl._io import digest
    rows=[{'scenario_id':str(i),'status':'PASS','family':family,'opponent':opponent,
      'metrics':{'horizon':1,'Human':{'cohort_score':score,'initial_controllers':1,'initial_individual_survival_seconds':survival}}} for i,score in enumerate(scores)]
    value={'split':'validation','status':'PASS','expected_cases':len(rows),'opponent':opponent,'rows':rows}
    value['outcomes_sha256']=digest(rows);return value


def baseline(score=0,survival=1):return {'id':'reference','report':report([score],survival)}


def rank(values):
    from zombie_sim.marl.tuning import rank_trials
    return rank_trials(values,[baseline()], 'Human')


def tracks_input(frames):
    samples=[]
    for frame in frames:
        agents=[]
        for j,group in enumerate(frame['components']):
            agents.extend({'id':a,'type':'Human','life':100,'position':[j*100,k]} for k,a in enumerate(group))
        samples.append({'time':frame['time'],'agents':agents})
    return samples


def execute(request,context):
    from zombie_sim.marl import evaluation,statistics,emergence,tuning,experiments
    from zombie_sim.marl._io import digest,file_digest,write_json
    op=request['operation'];p=request['inputs'];out=Path(context['output_dir']);value=None
    if op=='tuning.enumerate':
        configs=[c for c in tuning.GRID if all(c[k] in values for k,values in p['grid'].items())]
        trials=[(c['id'],seed) for c in configs for seed in p['seeds']]
        value={'configuration_count':len(configs),'trial_count':len(trials),'duplicate_trial_ids':[k for k,n in Counter(trials).items() if n>1],
               'unknown_settings':[k for k in p['grid'] if k not in tuning.GRID[0]]}
    elif op=='tuning.select':
        reads=[]
        class Scores(dict):
            def __getitem__(self,k):
                if k=='test':reads.append(k);raise AssertionError('sealed test accessed')
                return super().__getitem__(k)
        rows=[Scores(x) for x in p['scores']]
        got=rank([{'id':x['id'],'report':report([x['validation']])} for x in rows])
        value={'selected':got['selected']['id'],'test_reads':reads}
    elif op=='tuning.family_weights':
        aggregates={}
        for name,cells in p['scores'].items():
            combined=report([])
            for family,score in cells.items():combined['rows'].extend(report([score]*p['family_counts'][family],family=family)['rows'])
            combined['expected_cases']=len(combined['rows']);combined['outcomes_sha256']=digest(combined['rows'])
            aggregates[name]=evaluation.aggregate(combined,'Human')['cohort_score']
        got=rank([{'id':k,'report':report([v])} for k,v in aggregates.items()])
        value={'selected':got['selected']['id'],'aggregates':aggregates}
    elif op=='tuning.select_checkpoint':
        got=rank([{'id':x['id'],'checkpoint':i,'report':report([x[p['metric']]])} for i,x in enumerate(p['scores'])])
        value={'selected':got['selected']['id']}
    elif op=='tuning.guard':
        got=tuning.rank_trials([{'id':x['id'],'report':report([x['score']],1-x['survival_decline'])} for x in p['candidates']],
                              [baseline()], 'Human',tolerance=p['maximum_decline'])
        value={'selected':got['selected']['id'],'inadmissible':[x['id'] for x in got['trials'] if not x['eligible']]}
    elif op=='data.forbidden_read':
        experiments.prepare_splits(out/'splits',train_count=1,validation_count=1,test_count=1)
        splits=experiments.ScenarioSplits(out/'splits/manifest.json')
        purpose={'trainer':'training','normalizer':'normalization','curriculum':'selection','archive':'selection','tuner':'tuning'}[p['consumer']]
        rows=[];error=None
        try:rows=splits.load(p['partition'],purpose=purpose)
        except ValueError as exc:error=exc
        value={'error_category':'split_access_denied' if error else None,'returned_rows':len(rows),
               'rejected_partitions':[x['split'] for x in splits.access_trace if not x['accepted']]}
    elif op=='data.overlap':
        data={'schema':'zombie-sim/task-splits-v1','partitions':{}}
        for name,rows in [('train',p['train']),('test',p['test']),('validation',[{'seed':3,'layout':'unique'}])]:
            data['partitions'][name]={'ids':[digest(x['layout']) for x in rows],'seeds':[x['seed'] for x in rows],'count':len(rows),'file':name+'.json','sha256':'unused'}
        write_json(out/'splits.json',data);error=None
        try:experiments.ScenarioSplits(out/'splits.json')
        except ValueError as exc:error=exc
        value={'error_category':'split_overlap' if error else None,'overlap_layouts':sorted({x['layout'] for x in p['train']}&{x['layout'] for x in p['test']})}
    elif op=='tuning.baseline':
        values=[{'id':name,'report':report([score])} for name,score in p['validation'].items()]
        got=tuning.rank_trials(values,values,'Human')
        value={'selected_baseline':got['baseline']['id'],'test_reads':[]}
    elif op=='evaluation.resample':
        matrix=p['matrix'];records=[{'training_seed':i,'family':'f','scenario_id':str(j),'difference':x} for i,row in enumerate(matrix) for j,x in enumerate(row)]
        nested=p['design']=='independent_scenarios';indices={'training':p['replicate_indices'],
          'worlds':[{'f':xs} for xs in p['scenario_indices']] if nested else {'f':p['scenario_indices']}}
        got=statistics.paired_interval(records,design='nested' if nested else 'crossed',indices=[indices])
        sampled=[[matrix[seed][j] for j in (p['scenario_indices'][i] if nested else p['scenario_indices'])] for i,seed in enumerate(p['replicate_indices'])]
        value={'sampled_values':sampled,'mean':got['resampled_means'][0]}
    elif op=='evaluation.quantiles':value={'quantiles':[statistics._quantile(p['values'],q) for q in p['probabilities']]}
    elif op=='evaluation.capability_gate':
        interval={'mean':p['delta'],'calibrated_95':[p['ci_low'],1]}
        full=statistics.capability_gate(interval,-p['survival_decline'])
        practical=statistics.capability_gate({'mean':p['delta'],'calibrated_95':[1,1]},0)['pass']
        confidence=statistics.capability_gate({'mean':1,'calibrated_95':[p['ci_low'],1]},0)['pass']
        survival=statistics.capability_gate({'mean':1,'calibrated_95':[1,1]},-p['survival_decline'])['pass']
        value={'practical':practical,'confidence':confidence,'survival_guard':survival,'qualified':full['pass']}
    elif op=='evaluation.provenance':
        got=report([.5]);got['rows'][0]['metrics']['Human']['cohort_score']+=.1
        error=None
        try:evaluation.verify_report(got)
        except ValueError as exc:error=exc
        value={'error_category':'report_provenance_mismatch' if error else None}
    elif op=='emergence.groups':
        agents=[{'id':k,'position':v,'type':'Human','life':100} for k,v in p['positions'].items()]
        got=emergence.persistent_groups([{'time':t,'agents':agents} for t in p['times']],p['radius'],p['minimum_size'],p['minimum_duration'])
        track=got['all_tracks'][0]
        value={'component_members':track['members'],'duration':track['duration'],'persistent':bool(got['groups'])}
    elif op=='emergence.membership':
        got=emergence.persistent_groups(tracks_input(p['frames']),minimum_size=p['minimum_size'],overlap=p['jaccard_threshold'])
        tracks=got['all_tracks'];duplicated=[]
        for a in tracks:
            for b in tracks:
                if a['track_id']>=b['track_id']:continue
                if set(a['members'])&set(b['members']):duplicated.append(max(0,min(a['last_seen'],b['last_seen'])-max(a['first_seen'],b['first_seen'])))
        value={'maximum_duplicated_track_time':max(duplicated,default=0),
          'subminimum_components_recorded_as_groups':sum(len(t['members'])<p['minimum_size'] for t in tracks),
          'ended_tracks_at_2':sum(t['last_seen']==1 for t in tracks)}
    elif op=='emergence.role_entropy':
        groups=emergence.components([{'id':str(i),'type':'Human','life':100,'position':[0,0],'role':r} for i,r in enumerate(p['roles'])])
        value={'entropy':groups[0]['role_entropy_bits']*math.log(2),'counts':groups[0]['role_counts']}
    elif op=='emergence.signal_ablation':
        from zombie_sim.marl.encoding import apply_ablations,empty_memory
        from zombie_sim.marl.candidates import NeutralCandidateGenerator
        from zombie_sim.testing import fixture_config
        from zombie_sim.engine import Simulation
        sim=Simulation(fixture_config({'agents':[{'id':'a','type':'Human','x':10,'y':10}], 'length':100,'width':100},{'decision_mode':'scripted','horizon':1}))
        try:obs=sim.observe('a')
        finally:sim.close()
        raw=deepcopy(p['live_signals']);obs['received_signals']=raw
        memory=empty_memory();memory['cache']=[{'provenance':x.get('source'),**x} for x in p['cache']]
        cleaned,mem=apply_ablations(obs,memory,{'no_signals':True})
        candidates=NeutralCandidateGenerator().generate(cleaned,mem)
        value={'actor_signals':cleaned['received_signals'],'signal_cache':[x for x in mem['cache'] if x.get('provenance')=='signal'],
          'signal_candidates':[x for x in [c.intent.to_record() for c in candidates] if x.get('source')=='signal'],'raw_signal_ids':[x['id'] for x in raw]}
    elif op=='tuning.failed_trial':
        ledger=tuning.TuningLedger(out/'ledger.json',[{'id':p['trial']}],1000)
        ledger.launch(p['trial']);ledger.charge(p['trial'],p['consumed_decisions'])
        try:
            if p['failure']=='nan_score':evaluation.verify_report(report([float('nan')]))
            elif p['failure']=='missing_seed':
                r=report([1]);r['expected_cases']=len(p['required_seeds']);evaluation.verify_report(r)
            elif p['failure']=='timeout':raise TimeoutError('controlled trial timeout')
            else:raise RuntimeError('controlled trial crash')
        except (ValueError,RuntimeError,TimeoutError) as exc:ledger.finish(p['trial'],failure=exc)
        value={'eligible_trials':[x['id'] for x in ledger.eligible()],
          'retained_attempts':[x['id'] for x in ledger.state['trials'] if x['attempts']],'charged_decisions':ledger.state['consumed']}
    elif op=='tuning.budget':
        jobs=[{'id':'prior'}]+[{'id':x} for x in p['queued_trials']]
        ledger=tuning.TuningLedger(out/'ledger.json',jobs,p['budget']);ledger.launch('prior');ledger.charge('prior',p['already_consumed']);ledger.finish('prior',{})
        launched=[x for x in p['queued_trials'] if ledger.launch(x)]
        value={'launched_trials':launched,'consumed':ledger.state['consumed'],
          'queued_trials':[x['id'] for x in ledger.state['trials'] if x['status']=='PENDING']}
    elif op=='tuning.resume':
        import itertools
        keys=sorted(p['grid']);jobs=[{'id':str(i)+':'+str(seed),'values':dict(zip(keys,vals)),'seed':seed} for i,vals in enumerate(itertools.product(*(p['grid'][k] for k in keys))) for seed in p['seeds']]
        def complete(ledger,subset):
            for job in subset:
                if ledger.launch(job['id']):ledger.charge(job['id'],1);ledger.finish(job['id'],{'score':job['seed']*job['values']['learning_rate']})
        ref=tuning.TuningLedger(out/'reference.json',jobs,len(jobs));complete(ref,jobs)
        resumed=tuning.TuningLedger(out/'resumed.json',jobs,len(jobs));complete(resumed,jobs[:p['pause_after_trials']])
        resumed=tuning.TuningLedger(out/'resumed.json',jobs,len(jobs),resume=True);complete(resumed,jobs)
        def selected(ledger):return rank([{'id':x['id'],'report':report([x['payload']['score']])} for x in ledger.eligible()])['selected']['id']
        ids=[x['id'] for x in resumed.eligible()]
        value={'reference_trial_ids':[x['id'] for x in ref.eligible()],'resumed_trial_ids':ids,
          'reference_selection':selected(ref),'resumed_selection':selected(resumed),'duplicate_trials':[x for x,n in Counter(ids).items() if n>1]}
    elif op=='tuning.selection_integrity':
        experiments.prepare_splits(out/'splits',train_count=1,validation_count=1,test_count=1)
        frozen=tuning.freeze_selection(out/'selection.json',artifacts={},split_manifest=out/'splits/manifest.json',settings={},validation=[report([.5])],baselines=['utility'])
        frozen[p['changed']]={'tampered':True};error=None
        try:tuning.verify_selection(frozen)
        except ValueError as exc:error=exc
        value={'error_category':'selection_manifest_mismatch' if error else None}
    elif op=='evaluation.lifecycle':
        from zombie_sim.marl.trajectories import RolloutStore,ControllerKey
        with RolloutStore(out/'lifetimes.sqlite') as store:
            first=store.add_controller(ControllerKey('world',p['agent'],0,p['initial_species'],'v0'),0)
            store.end_controller(first,p['conversion_at'],'conversion')
            second=store.add_controller(ControllerKey('world',p['agent'],1,'Zombie','v0'),p['conversion_at'])
            store.end_controller(second,p['death_at'],'death')
            rows=[dict(r) for r in store.rows('SELECT agent,species,start,end,reason FROM controllers')]
        value=evaluation.controller_metrics(rows,p['horizon'])[p['agent']]
    elif op in ('evaluation.events','emergence.interactions'):
        got=emergence.interaction_metrics(p['events']);value={**got,'healing':got['actual_healing']}
    elif op=='evaluation.unit_of_analysis':
        worlds=p['worlds'];records=[{'training_seed':seed,'family':'f','scenario_id':w['id'],'difference':w['score']} for seed in [0,1] for w in worlds]
        indices=[{'training':[0,1],'worlds':{'f':list(range(len(worlds)))}}]
        got=statistics.paired_interval(records,indices=indices);reverse=statistics.paired_interval(list(reversed(records)),indices=indices)
        pairs=p['paired_scores'];swapped=[{'training_seed':i,'family':'f','scenario_id':'paired','difference':b-a} for i,(a,b) in enumerate(zip(pairs['first'],pairs['second']))]
        swap=statistics.paired_interval(swapped,indices=[{'training':[0,1],'worlds':{'f':[0]}}])
        value={'independent_worlds':got['worlds_per_family']['f'],'mean':got['mean'],'original':got,'permuted':reverse,'difference_swapped':swap['mean']}
    elif op=='evaluation.crossplay':value=evaluation.crossplay_summary(p['scores'],p['policies'])
    elif op=='evaluation.completeness':value=evaluation.completion_summary(p['episodes'],p['required_seeds'],primary=p['primary'],exploratory=p['exploratory'])
    elif op=='evaluation.distribution_labels':value=evaluation.distribution_labels(p['train_layouts'],p['test_layouts'],scale=p['scale'],crowding=p['crowding'])
    elif op=='emergence.claim':value=emergence.cooperation_assessment(persistent_groups=p['persistent_group_count'],successful_help=p['successful_help_events'],controlled_gain=p['controlled_survival_gain'])
    elif op=='emergence.verdict':value=emergence.cooperation_assessment(complete=p['analysis_complete'],effect_interval=p['effect_ci'],required_cells=p['sensitivity_cells_required'],observed_cells=p['sensitivity_cells_present'])
    elif op=='emergence.memory_ablation':
        from zombie_sim.marl.encoding import empty_memory,apply_ablations
        memory=empty_memory();memory['hidden'][0]=.5;memory['cache']=[{'id':'dated','provenance':'direct'}]
        mode={'gru':'gru','cache':'cache','both':'memory'}[p['mode']]
        _,cleaned=apply_ablations({},memory,{'no_'+mode:True})
        value={'gru_nonzero_values':sum(x!=0 for x in cleaned['hidden']),'cache_records':len(cleaned['cache'])}
    elif op=='resources.preflight':
        from zombie_sim.marl import resources
        from unittest.mock import patch
        original=resources.importlib.import_module
        def importing(name,*a,**k):
            if name==p['inject_missing_dependency']:raise ModuleNotFoundError(name)
            return original(name,*a,**k)
        with patch.object(resources.importlib,'import_module',side_effect=importing):value=resources.preflight(p['device'])
    elif op=='resources.disk_reserve':
        from zombie_sim.marl.resources import check_storage
        from types import SimpleNamespace
        error=None;launches=[]
        try:check_storage(out,p['projected_bytes'],reserve_fraction=p['reserve_fraction'],usage=lambda path:SimpleNamespace(free=p['free_bytes']));launches.append('started')
        except OSError as exc:error=exc
        value={'launches':len(launches),'error_category':'insufficient_storage' if error else None}
    elif op=='resources.profile_accounting':
        from zombie_sim.marl.resources import throughput
        value=throughput(learning_decisions=p['learning_decisions'],wall_seconds=p['wall_seconds'],simulated_seconds=p['simulated_seconds'],retained_bytes=p['bytes'])
    elif op=='resources.scale_report':
        from zombie_sim.marl.resources import run_scope
        value=run_scope(p['agents'],p['simulated_until'],p['required_horizon'])
    elif op=='evaluation.read_only':
        import torch
        from unittest.mock import patch
        from zombie_sim.marl.model import MARLModel,_tensor_checksum
        from zombie_sim.marl.encoding import SCALES
        from zombie_sim.storage import History
        torch.set_num_threads(1)
        models=[];before=[];optimizer_calls=[];memory_samples=[];episode_sizes=[]
        original_policy=evaluation.policy_from_spec;original_memory=MARLModel.initial_memory
        from zombie_sim.marl import collector
        original_collect=collector.collect_episode
        def policy(*a,**k):
            model=original_policy(*a,**k);models.append(model);before.append(_tensor_checksum(model.actor));return model
        def memory(model,agent):
            value=original_memory(model,agent);memory_samples.append(len(value['cache']));return value
        def collect(*a,**k):
            prior=len(memory_samples);rollout=original_collect(*a,**k)
            episode_sizes.append(max(memory_samples[prior:],default=-1));return rollout
        def trap(*a,**k):optimizer_calls.append('step');raise AssertionError('Optimizer called during evaluation')
        scenarios=[{'instance_id':'episode'+str(i),'family':'tiny','scenario':{'seed':i+31,'horizon':1,'world':{'length':50,'width':50},'population':{'humans':2,'zombies':1,'infected':0}}} for i in range(p['episodes'])]
        normalizer_before=digest(SCALES)
        with patch.object(evaluation,'policy_from_spec',side_effect=policy),patch.object(MARLModel,'initial_memory',new=memory),patch.object(collector,'collect_episode',side_effect=collect),patch.object(torch.optim.Adam,'step',new=trap):
            got=evaluation.evaluate(scenarios,{'Human':'marlHuman/v1','Zombie':'marlZombie/v1'},out/'evaluation',settings={'min_free_bytes':0})
        evaluation.verify_report(got)
        history=History(got['rows'][0]['history_path'],read_only=True)
        try:world_before=digest(history.state_at(0));world_after=digest(history.state_at())
        finally:history.close()
        value={'weights_before':before,'weights_after':[_tensor_checksum(model.actor) for model in models],
          'normalizer_before':normalizer_before,'normalizer_after':digest(SCALES),'optimizer_calls':optimizer_calls,
          'episode_initial_memory_sizes':episode_sizes,'world_before':world_before,'world_after':world_after}
    elif op=='resources.stream':
        from zombie_sim.marl.trajectories import RolloutStore,ControllerKey
        recorded=[];largest=0;total_missing=0
        for count in p['decision_counts']:
            with RolloutStore(out/('stream-'+str(count)+'.sqlite')) as store:
                controller=store.add_controller(ControllerKey('world','a',0,'Human','v0'),0)
                for i in range(count):store.record_policy(i,'a',controller,{'ordinal':i})
                store.flush();cursor=store.connection.execute('SELECT data FROM policy_decisions ORDER BY id')
                seen=[]
                while batch:=cursor.fetchmany(p['buffer_limit']):largest=max(largest,len(batch));seen.extend(json.loads(x[0])['ordinal'] for x in batch)
                recorded.append(len(seen));total_missing+=len(set(range(count))-set(seen))
        value={'max_buffer_rows':largest,'recorded_rows':recorded,'dropped_history_rows':total_missing}
    elif op=='resources.write_fault':
        import errno,multiprocessing
        import torch
        from unittest.mock import patch
        from zombie_sim.marl.trajectories import RolloutStore
        from zombie_sim.marl.collector import collect_episode
        torch.set_num_threads(1);initial={x.pid for x in multiprocessing.active_children()};error=None
        def fail(store):raise OSError(errno.ENOSPC,'controlled disk-full commit')
        try:
            with patch.object(RolloutStore,'flush',new=fail):
                collect_episode({'seed':9,'horizon':1,'world':{'length':50,'width':50},'population':{'humans':2,'zombies':1,'infected':0}}, {},output_dir=out/'episode',settings={'min_free_bytes':0})
        except OSError as exc:error=exc
        value={'partial_publications':len(list((out/'episode').glob('episode.json'))),'error_category':'storage_error' if error and error.errno==errno.ENOSPC else None,
          'leaked_workers':[x.pid for x in multiprocessing.active_children() if x.pid not in initial]}
    elif op=='resources.full_baseline':
        import torch
        from zombie_sim.marl.collector import collect_episode
        from zombie_sim.marl.resources import run_scope
        torch.set_num_threads(1)
        rollout=collect_episode({'preset':'baseline_v0.1','seed':93,'horizon':p['horizon']}, {},output_dir=out/'baseline',settings={'min_free_bytes':0})
        metrics=rollout.metrics;final=sum(metrics['final_counts'][k] for k in ['humans','zombies'])
        value={'initial_population':metrics['n0'],'final_time':metrics['simulated_seconds'],'complete_history':Path(rollout.history_path).is_file(),
          'terminal_reason':'all_dead' if not final else 'horizon','final_living_population':final}
        paths=[Path(rollout.path),Path(rollout.history_path)]
        return {'result':value,'artifacts':[{'path':str(x.relative_to(out)),'sha256':file_digest(x),'size_bytes':x.stat().st_size} for x in paths]}
    else:raise NotImplementedError(op)
    return {'result':value}
