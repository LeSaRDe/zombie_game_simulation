"""Workflow assertions on actual collector/trainer/tuner traces."""
from .common import *


def cases():
    out=[]
    out.append(case('T3-COLLECT-001','collector.batch_order',{'world':world(),'orders':[['a','ally','enemy'],['enemy','ally','a']],
      'contention':{'resource':'MEDICAL_SUPPLY','quantity':1}},
      [equal('/result/observations_forward','/result/observations_reverse'),equal('/result/world_forward','/result/world_reverse')]))
    out.append(case('T3-COLLECT-002','collector.roster',{'roles':ROLES,'horizon':5,'initially_busy':['a0'],'dies_at_2':['a1']},
      [equal('/result/expected_eligible_from_ledger','/result/collected_ids'),check('/result/dead_decisions',[]),
       check('/result/role_cases',10)],post=['unique_decisions']))
    for round in ['Human','Zombie']:
        out.append(workflow('T3-COLLECT-003','collector.conversion',{'learning_species':round,'conversion_at':2,'busy_action':'move',
          'human_model':'h0','zombie_model':'z0','human_memory':[.25]*128},
          {'retired_species':'Human','new_species':'Zombie','new_role':None,'new_hidden':[0.]*128,
           'new_model':'z0','zombie_learning':round=='Zombie','retired_active_action':None,'reservations':[]},variant=round))
    out.append(workflow('T3-COLLECT-004','collector.temporary_extinction',{'world':{'humans':1,'zombies':1},
      'zombie_death_at':1,'conversion_at':3,'horizon':5},
      {'world_end':5,'zombie_population_times':[0,1,3,5],'zombie_populations':[1,0,1,1],'zombie_controller_generations':2}))
    for end,result in [(2.9,'CURED'),(3,'CONVERTED'),(3.1,'CONVERTED')]:
        out.append(workflow('T3-COLLECT-005','collector.treatment_deadline',{'deadline':3,'treatment_completion':end},
          {'episode_outcome':result,'identity_count':2},variant=str(end)))
    out.append(workflow('T3-COLLECT-005','collector.lethal_bite',{'target_life':1,'hit_draw':0,'infection_draw':0},
      {'target_status':'DEAD','new_infection_episodes':0,'zombie_enrollments':0},variant='lethal'))
    out.append(case('T3-COLLECT-006','collector.drain',{'world_decisions':{'A':3,'B':5},'target':4,
      'interleaving':['A1','B1','A2','B2','A3','B3','B4','B5'],'pending_action_world':'B'},
      [check('/result/collected_decisions',8),check('/result/overshoot',4),check('/result/new_worlds_after_target',[]),
       check('/result/update_after_decision',8),check('/result/early_weight_updates',[])],post=['unique_decisions']))
    out.append(workflow('T3-COLLECT-007','collector.stale_shard',{'active_version':'h1','shard_version':'h0'},
      {'error_category':'policy_version_mismatch','optimized_rows':0}))
    for reason in ['horizon','all_dead','human_extinct','zombie_extinct']:
        out.append(workflow('T3-COLLECT-008','collector.terminal_rules',{'condition':reason,'horizon':5,'pending_infection':True},
          {'world_terminal':reason in ['horizon','all_dead'],'individual_bootstrap':0 if reason in ['horizon','all_dead'] else 1},variant=reason))
    out.append(case('T3-TRAIN-001','training.smoke',{'species':'Human','scenario':{'humans':2,'zombies':1,'horizon':4},
      'decisions':32,'seed':7001,'epochs':2,'imitation':False},
      [different('/result/initial_weights','/result/final_weights'),check('/result/optimizer_steps',[1,10000],'between'),
       check('/result/learning_decisions',[32,10000],'between'),check('/result/nonfinite_values',[]),check('/result/teacher_calls',[])],
      profile='cpu-training',post=['training_trace']))
    out.append(workflow('T3-TRAIN-002','training.curriculum',{'draws':[.0,.499,.5,.749,.75,.999],
      'current_score':.8,'retained_score':.2,'retained_floor':.5},
      {'task_groups':['current','current','prior','prior','randomized','randomized'],'promotions':[]}))
    out.append(workflow('T3-TRAIN-003','training.teacher_guard',{'seed':4,'initialization':'random','trap_teacher':True,'utility_opponents':True},
      {'teacher_calls':[],'actor_tactical_features':[],'imitation_artifact_reads':[]}))
    for history in [False,True]:
        draws=[0,.499,.5,.799,.8,.999]
        categories=['latest','latest','archive','archive','utility','utility'] if history else ['latest']*4+['utility']*2
        out.append(workflow('T3-TRAIN-004','league.sample',{'draws':draws,'history_available':history},
          {'categories':categories},variant=str(history)))
    out.append(workflow('T3-TRAIN-005','league.freeze',{'initial_opponent':'z0','published_midworld':'z1','tamper_archive':True},
      {'active_world_opponent':'z0','new_world_opponent':'z1','tamper_error':'artifact_mismatch'}))
    out.append(case('T3-TRAIN-006','training.seed_streams',{'seed':197,'workers':[1,2],'completion_orders':['forward','reverse']},
      [equal('/result/schedule_one','/result/schedule_two'),check('/result/seed_collisions',[])]))
    out.append(case('T3-TRAIN-007','training.critic_comparison',{'returns':'full_episode','events':[{'time':2,'actor':'a','kind':'death'}],
      'world_horizon':5,'algorithms':['ippo','centralized']},
      [equal('/result/ippo_targets','/result/centralized_targets'),check('/result/ippo_global_reads',[]),
       equal('/result/ippo_candidates','/result/centralized_candidates'),check('/result/retained_dead_actor_rows',[1,1000],'between')]))
    out.append(workflow('T3-TRAIN-008','training.counter_probe',{'events':12,'opponent_decisions':7,'learner_decisions':5,'burn_in':2,'optimizer_steps':3},
      {'budget_decisions':5,'simulator_events':12,'burn_in_rows':2,'optimizer_steps':3}))
    grid={'learning_rate':[.0003,.0001],'clip':[.2,.1]}
    out.append(workflow('T3-TUNE-001','tuning.enumerate',{'grid':grid,'seeds':[1,2,3]},
      {'configuration_count':4,'trial_count':12,'duplicate_trial_ids':[],'unknown_settings':[]}))
    scores=[{'id':'A','train':.9,'validation':.4,'test':.95},
      {'id':'B','train':.5,'validation':.6,'test':.1},{'id':'C','train':.7,'validation':.6,'test':.8}]
    out.append(workflow('T3-TUNE-002','tuning.select',{'scores':scores,'tie_order':['A','B','C'],'forbid_test_reads':True},
      {'selected':'B','test_reads':[]},variant='ranking'))
    out.append(workflow('T3-TUNE-002','tuning.family_weights',{'family_counts':{'X':9,'Y':1},
      'scores':{'A':{'X':1,'Y':0},'B':{'X':.6,'Y':.6}},'weights':{'X':.5,'Y':.5}},
      {'selected':'B','aggregates':{'A':.5,'B':.6}},variant='aggregation'))
    out.append(workflow('T3-TUNE-003','tuning.select_checkpoint',{'scores':[{'id':'early','validation':.72},
      {'id':'late','validation':.66}],'metric':'validation'}, {'selected':'early'}))
    out.append(workflow('T3-TUNE-004','tuning.guard',{'candidates':[{'id':'A','score':.9,'survival_decline':.1},
      {'id':'B','score':.7,'survival_decline':.02}],'maximum_decline':.05}, {'selected':'B','inadmissible':['A']}))
    for consumer in ['trainer','normalizer','curriculum','archive','tuner']:
        out.append(workflow('T3-TUNE-005','data.forbidden_read',{'consumer':consumer,'partition':'test','selection_frozen':False},
          {'error_category':'split_access_denied','returned_rows':0,'rejected_partitions':['test']},variant=consumer))
    out.append(workflow('T3-TUNE-006','data.overlap',{'train':[{'seed':1,'layout':'same'}],
      'test':[{'seed':2,'layout':'same'}]}, {'error_category':'split_overlap','overlap_layouts':['same']}))
    for failure in ['crash','timeout','nan_score','missing_seed']:
        out.append(workflow('T3-TUNE-007','tuning.failed_trial',{'failure':failure,'trial':'A','consumed_decisions':11,'required_seeds':[1,2,3]},
          {'eligible_trials':[],'retained_attempts':['A'],'charged_decisions':11},variant=failure))
    out.append(workflow('T3-TUNE-008','tuning.budget',{'budget':4,'already_consumed':4,'queued_trials':['B','C']},
      {'launched_trials':[],'consumed':4,'queued_trials':['B','C']}))
    out.append(case('T3-TUNE-009','tuning.resume',{'grid':grid,'seeds':[1,2],'pause_after_trials':3},
      [equal('/result/reference_trial_ids','/result/resumed_trial_ids'),equal('/result/reference_selection','/result/resumed_selection'),
       check('/result/duplicate_trials',[])],profile='cpu-training'))
    for changed in ['objective','validation','baseline','analysis_code','selected_weights']:
        out.append(workflow('T3-TUNE-010','tuning.selection_integrity',{'changed':changed,'frozen':True},
          {'error_category':'selection_manifest_mismatch'},variant=changed))
    out.append(workflow('T3-TUNE-011','tuning.baseline',{'validation':{'A':.6,'B':.7},'test':{'A':.99,'B':.1},'forbid_test_reads':True},
      {'selected_baseline':'B','test_reads':[]}))
    return out
