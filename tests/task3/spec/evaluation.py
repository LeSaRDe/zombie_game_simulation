"""Evaluation, inference and recovery expectations independent of learned quality."""
from .common import *
from ..oracles.math import capability,quantile


def cases():
    out=[]
    out.append(case('T3-EVAL-001','evaluation.read_only',{'episodes':2,'trap_optimizer':True,'trap_normalizer_fit':True},
      [equal('/result/weights_before','/result/weights_after'),equal('/result/normalizer_before','/result/normalizer_after'),
       check('/result/optimizer_calls',[]),check('/result/episode_initial_memory_sizes',[0,0]),
       different('/result/world_before','/result/world_after')],profile='cpu-training'))
    out.append(workflow('T3-EVAL-002','evaluation.lifecycle',{'agent':'a','initial_species':'Human','conversion_at':3,'death_at':7,'horizon':10},
      {'human_survival':3,'identity_survival':7,'zombie_controller_survival':4,'conversion_count':1,'death_count':1,'censored':False}))
    out.append(workflow('T3-EVAL-003','evaluation.events',{'events':[
      {'kind':'cure','result':'SUCCEEDED'},{'kind':'cure','result':'FAILED_PRECONDITION'},
      {'kind':'first_aid','result':'SUCCEEDED','actual_healing':1},{'kind':'intent','result':'REJECTED'}]},
      {'cures':1,'actual_healing':1,'rejected_intents':1}))
    out.append(workflow('T3-EVAL-004','evaluation.resample',{'matrix':[[1,2],[3,4]],'replicate_indices':[1,0],
      'scenario_indices':[1,1],'design':'shared_scenarios'}, {'sampled_values':[[4,4],[2,2]],'mean':3},variant='shared'))
    out.append(workflow('T3-EVAL-004','evaluation.resample',{'matrix':[[1,2],[3,4]],'replicate_indices':[1,0],
      'scenario_indices':[[0,0],[1,1]],'design':'independent_scenarios'}, {'sampled_values':[[3,3],[2,2]],'mean':2.5},variant='nested'))
    out.append(workflow('T3-EVAL-004','evaluation.quantiles',{'values':[0,1,2,3],'probabilities':[.25,.5,.75]},
      {'quantiles':[.75,1.5,2.25]},variant='quantiles'))
    out.append(case('T3-EVAL-005','evaluation.unit_of_analysis',{'worlds':[{'id':'w1','agents':10,'score':1},
      {'id':'w2','agents':20,'score':3}],'duplicate_agent_rows':2,'reverse':True,'paired_scores':{'first':[1,3],'second':[0,2]}},
      [check('/result/independent_worlds',2),check('/result/mean',2),equal('/result/original','/result/permuted'),
       approx('/result/difference_swapped',-1)]))
    for i,(delta,low,decline) in enumerate([(.05,.001,.05),(.049,.001,0),(.1,0,0),(.1,.001,.051),(.1,-.01,0)]):
        out.append(workflow('T3-EVAL-006','evaluation.capability_gate',{'delta':delta,'ci_low':low,'survival_decline':decline},
          capability(delta,low,decline),variant=str(i)))
    out.append(workflow('T3-EVAL-007','evaluation.crossplay',{'policies':['rock','paper','scissors'],
      'scores':[[0,-1,1],[1,0,-1],[-1,1,0]]},
      {'matrix':[[0,-1,1],[1,0,-1],[-1,1,0]],'dominant_policies':[],'missing_cells':[]}))
    out.append(workflow('T3-EVAL-008','evaluation.completeness',{'required_seeds':[1,2,3],
      'episodes':[{'seed':1,'status':'complete'},{'seed':2,'status':'failed'}],'primary':['C_H'],'exploratory':['groups']},
      {'missing_seeds':[3],'failed_seeds':[2],'qualified':False,'confirmatory_metrics':['C_H']}))
    out.append(workflow('T3-EVAL-009','evaluation.distribution_labels',{'train_layouts':['A'],'test_layouts':['A','B'],
      'scale':{'agents':[10,20],'areas':[100,200]},'crowding':{'agents':[10,20],'areas':[100,100]}},
      {'unseen_layouts':['B'],'shared_layouts':['A'],'scale_density_equal':True,'crowding_density_equal':False}))
    out.append(workflow('T3-EVAL-010','evaluation.provenance',{'after_report_change':'raw_score'},
      {'error_category':'report_provenance_mismatch'}))
    for duration,persistent in [(9,False),(10,True),(11,True)]:
        out.append(workflow('T3-EMERGE-001','emergence.groups',{'positions':{'a':[0,0],'b':[0,10],'c':[0,20]},
          'times':list(range(duration+1)),'radius':10,'minimum_size':3,'minimum_duration':10},
          {'component_members':['a','b','c'],'duration':duration,'persistent':persistent},variant=str(duration)))
    out.append(workflow('T3-EMERGE-002','emergence.membership',{'frames':[
      {'time':0,'components':[['a','b','c']]},{'time':1,'components':[['a','b','c','d']]},
      {'time':2,'components':[['a','b'],['c','d']]},{'time':3,'components':[['a','b','e']]}],
      'minimum_size':3,'jaccard_threshold':.5},
      {'maximum_duplicated_track_time':0,'subminimum_components_recorded_as_groups':0,'ended_tracks_at_2':1}))
    out.append(case('T3-EMERGE-003','emergence.role_entropy',{'roles':['DOCTOR','WARRIOR','DOCTOR','WARRIOR']},
      [approx('/result/entropy',0.6931471805599453),check('/result/counts',{'DOCTOR':2,'WARRIOR':2})]))
    out.append(workflow('T3-EMERGE-004','emergence.interactions',{'events':[
      {'action':'treat_infection','result':'SUCCEEDED','actual_healing':0},
      {'action':'first_aid','result':'SUCCEEDED','actual_healing':1},
      {'action':'transfer','result':'FAILED_PRECONDITION'},{'action':'rally','result':'CANCELLED_BY_DEATH'}]},
      {'cures':1,'healing':1,'successful_transfers':0,'successful_rallies':0}))
    out.append(workflow('T3-EMERGE-005','emergence.claim',{'persistent_group_count':5,'resource_attraction':True,
      'successful_help_events':0,'controlled_survival_gain':0},
      {'proximity_evidence':True,'functional_cooperation':'NOT_SUPPORTED'}))
    out.append(workflow('T3-EMERGE-006','emergence.signal_ablation',{'from_episode_start':True,
      'live_signals':[{'id':'s','target':'e'}],'cache':[{'source':'signal','target':'e','position':[1,2]}],
      'candidates':[{'source':'signal','action':'move','target':'e'}]},
      {'actor_signals':[],'signal_cache':[],'signal_candidates':[],'raw_signal_ids':['s']}))
    for mode,gru,cache in [('gru',0,1),('cache',1,0),('both',0,0)]:
        out.append(workflow('T3-EMERGE-007','emergence.memory_ablation',{'mode':mode,'gru_nonzero_values':1,'cache_records':1},
          {'gru_nonzero_values':gru,'cache_records':cache},variant=mode))
    out.append(workflow('T3-EMERGE-008','emergence.verdict',{'analysis_complete':True,'effect_ci':[-.1,.1],
      'sensitivity_cells_required':4,'sensitivity_cells_present':4},
      {'procedure':'PASS','hypothesis':'INCONCLUSIVE'}))
    out.append(case('T3-ARTIFACT-001','artifact.simulation_roundtrip',{'species':'Human','world':world(),'time':2},
      [equal('/result/reference','/result/restored'),check('/result/critic_reads',[]),check('/result/pin_components','weights','contains')],
      profile='integration',post=['artifact_files']))
    for component in ['weights','normalizer','encoder','dependencies','species','shard']:
        out.append(workflow('T3-ARTIFACT-002','artifact.tamper',{'component':component},
          {'error_category':'artifact_mismatch','fallback_used':False},variant=component,profile='integration'))
    for stage in ['before_conversion','after_conversion','during_move','during_treatment']:
        for backend in ['memory','sqlite']:
            out.append(case('T3-ARTIFACT-003','artifact.simulation_resume',{'stage':stage,'backend':backend},
              [equal('/result/reference_world','/result/restored_world'),equal('/result/reference_events','/result/restored_events'),
               equal('/result/reference_memory','/result/restored_memory')],variant=stage+'_'+backend,profile='integration'))
    out.append(case('T3-ARTIFACT-004','artifact.training_resume',{'seed':5,'pause_after_update':1,'total_updates':2},
      [equal('/result/reference','/result/resumed'),check('/result/duplicate_optimized_row_ids',[])],
      profile='cpu-training',post=['artifact_files']))
    out.append(workflow('T3-ARTIFACT-005','artifact.partial_collection',{'supported_resume':'completed_update','interrupt_after_rows':3},
      {'segment_status':'INCOMPLETE','partial_rows_optimized':0,'retained_attempts':2,'resume_boundary':'completed_update'},profile='cpu-training'))
    out.append(case('T3-ARTIFACT-006','artifact.mid_collection_resume',{'busy_actors':2,'unfinished_shard':True,'required_capability':'mid_collection_resume'},
      [equal('/result/reference','/result/resumed'),check('/result/duplicate_rewards',[]),check('/result/duplicate_updates',[])],profile='optional-mid-resume'))
    for point in ['before_write','after_write','after_rename','after_register']:
        out.append(workflow('T3-ARTIFACT-007','artifact.crash_probe',{'point':point,'generations':[1,2]},
          {'mixed_generation_files':[],'valid_committed_generation':[1,2] if False else None},variant=point,profile='integration'))
        out[-1]['checks']=[check('/result/mixed_generation_files',[]),check('/result/valid_committed_generation',[1,2],'between')]
    out.append(workflow('T3-ARTIFACT-008','artifact.runtime_build',{'different_build':True},
      {'error_category':'artifact_mismatch'},variant='changed_build',profile='integration'))
    out.append(case('T3-ARTIFACT-008','artifact.runtime_build',{'different_build':False},
      [equal('/result/reference','/result/restored')],variant='same_build',profile='integration'))
    for species in ['Human','Zombie']:
        out.append(workflow('T3-SERVE-001','serving.assignments',{'default_species':species,'override':'custom','conversion_zombie':'z0'},
          {'default_applicability':species,'override_model':'custom','converted_model':'z0'},variant=species,profile='integration'))
    out.append(workflow('T3-SERVE-002','serving.worker_startup',{'fresh_process':True,'parent_only_registration':False},
      {'worker_registered_species':['Human','Zombie'],'unexpected_fallbacks':[]},profile='integration'))
    out.append(case('T3-SERVE-003','serving.interface_parity',{'interfaces':['cli','api','gui'],'human_model':'marlHuman/v1','zombie_model':'marlZombie/v1'},
      [equal('/result/cli','/result/api'),equal('/result/api','/result/gui'),check('/result/page_errors',[])],profile='browser'))
    out.append(workflow('T3-SERVE-004','serving.cancel_batch',{'actors':8,'cancel_during':'inference'},
      {'published_partial_decisions':0,'leaked_workers':[],'terminal_receipt':'cancelled'},profile='integration'))
    out.append(case('T3-SERVE-005','serving.legacy_regression',{'models':['defaultHuman/v1','defaultZombie/v1'],'new_models_disabled':True},
      [equal('/result/reference_events','/result/current_events'),equal('/result/reference_state','/result/current_state')],profile='integration'))
    for device in ['cpu','cuda']:
        out.append(workflow('T3-RESOURCE-001','resources.preflight',{'device':device,'inject_missing_dependency':'torch'},
          {'status':'ERROR','missing_dependencies':['torch'],'allocated_workers':0},variant=device))
    out.append(case('T3-RESOURCE-002','resources.stream',{'decision_counts':[100,1000],'buffer_limit':32,'retain_history':True},
      [check('/result/max_buffer_rows',[1,32],'between'),check('/result/recorded_rows',[100,1000]),check('/result/dropped_history_rows',0)],profile='cpu-training'))
    out.append(workflow('T3-RESOURCE-003','resources.disk_reserve',{'free_bytes':1000,'projected_bytes':900,'reserve_fraction':.2},
      {'launches':0,'error_category':'insufficient_storage'},variant='preflight'))
    out.append(workflow('T3-RESOURCE-003','resources.write_fault',{'error':'ENOSPC','fault_point':'history_commit'},
      {'partial_publications':0,'error_category':'storage_error','leaked_workers':[]},variant='write',profile='integration'))
    out.append(workflow('T3-RESOURCE-004','resources.profile_accounting',{'learning_decisions':100,'wall_seconds':2,
      'simulated_seconds':10,'bytes':1000,'optimizer_seconds':.5,'opponent_decisions':200},
      {'learning_decisions_per_second':50,'simulated_seconds_per_wall_second':5,'bytes_per_learning_decision':10}))
    out.append(workflow('T3-RESOURCE-005','resources.scale_report',{'agents':1000,'simulated_until':5,'required_horizon':1800},
      {'scope':'prefix','full_baseline_qualified':False},variant='prefix'))
    out.append(case('T3-RESOURCE-005','resources.full_baseline',{'agents':1000,'horizon':1800,'retain_history':True},
      [check('/result/initial_population',1000),check('/result/complete_history',True)],
      variant='full',profile='scale',post=['artifact_files','world_terminal']))
    return out
