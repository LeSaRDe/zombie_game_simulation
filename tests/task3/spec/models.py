"""Model, encoding and candidate contracts from observable semantics."""
from copy import deepcopy
from .common import *
from tests.spec.actions import cases as action_cases


def cases():
    out=[]
    for species,roles in ROLES.items():
        for role in roles:
            out.append(workflow('T3-SPEC-001','config.resolve',{'species':species,'role':role},
              {'species':species,'role':role,'actor_family':species},variant=species+'_'+str(role)))
    for i,(name,value) in enumerate([('alpha',-1),('alpha',1.1),('eta',-1),('beta',-1),('tau',0),('horizon',0),
                       ('population',0),('population',True),('learning_rate',0),('clip',1),('unknown_option',1),
                       ('learning_rate',{'$nonfinite':'nan'})]):
        out.append(case('T3-SPEC-002','config.validate',{'config':{name:value}},
          [check('/result/errors/*/path',name,'contains'),check('/result/allocations',0)],variant=str(i)))
    for field in ['objective','candidate_limit','action_grid','scenario','split']:
        out.append(case('T3-SPEC-003','config.fingerprints',{'changed_field':field,'base':{'species':'Human'}},
          [different('/result/before','/result/after')],variant=field))
    for mechanic in ['births','revival','automatic_role_change','learned_signal_alphabet']:
        out.append(workflow('T3-SPEC-004','config.validate_mechanic',{'mechanic':mechanic,'ontology':'v0.1'},
          {'error_category':'unsupported_semantics'},variant=mechanic))
    out.append(case('T3-OBS-001','encoder.feature_probe',{'self':{'life':50,'stamina':25,'hunger':0},
      'absent':['infection_progress'],'feature_scales':{'life':100,'stamina':100,'hunger':100}},
      [approx('/result/features/life',.5),approx('/result/features/stamina',.25),check('/result/features/hunger',0),
       check('/result/presence/hunger',1),check('/result/presence/infection_progress',0)]))
    for hidden in ['agents','geometry','opponent_memory']:
        out.append(case('T3-OBS-002','encoder.hidden_independence',{'world':world(),'hidden_mutation':hidden,'seed':17},
          [close('/result/actor_before','/result/actor_after'),close('/result/candidates_before','/result/candidates_after'),
           close('/result/probabilities_before','/result/probabilities_after'),check('/result/global_queries',[])],variant=hidden))
    out.append(case('T3-OBS-003','encoder.excluded_fields',{'world':world(),'injected':{'model_path':'/secret/artifact',
       'raw_numeric_id':999999,'utility_score':1e9,'unrelated_bookkeeping':123}},
       [close('/result/base','/result/injected'),check('/result/used_excluded_fields',[])]))
    out.append(case('T3-OBS-004','encoder.permutation',{'world':world(),'permutation':[2,0,1],
      'rename':{'a':'x','ally':'y','enemy':'z'},'ties':False},
      [close('/result/original','/result/aligned_permuted'),close('/result/intent_probabilities','/result/aligned_intent_probabilities')]))
    caps={'agents':64,'surfaces':64,'objects':32,'signals':32,'cache':128}
    for kind,cap in caps.items():
        for size in [0,1,cap,cap+1]:
            out.append(workflow('T3-OBS-005','encoder.capacity',{'kind':kind,'count':size,'cap':cap,'distinct_distances':True},
              {'retained_count':min(size,cap),'overflow_count':max(0,size-cap)},variant=kind+'_'+str(size)))
    out.append(workflow('T3-OBS-006','encoder.stale_geometry',{'visible_segments':[[[10,10],[12,10]]],
      'report':{'target':'enemy','position':[12,12],'observed_at':0},'now':20,'signal_expires_at':8},
      {'reconstructed_hidden_corners':[],'direct_attack_targets':[],'report_age':20,'live_signals':[]}))
    out.append(case('T3-OBS-007','encoder.normalization',{'training':[1,2,3],'validation':[1000],'test':[-1000]},
      [approx('/result/training_mean',2),close('/result/before_evaluation','/result/after_evaluation'),
       check('/result/fit_partitions',['train'])]))
    old={c['actions'][0]:c for c in action_cases() if c['id'].endswith('_success')}
    for action in ACTIONS:
        fixture=deepcopy(old[action]['request']['setup'])
        out.append(case('T3-ACT-001','candidates.action_witness',{'world':fixture,'actor':'a','choose_action':action,
           'seed':41,'action_draws':old[action]['request']['draws']},
          [check('/result/candidate_action_names',action,'contains'),check('/result/submitted_action',action),
           check('/result/admission','ADMITTED')],variant=action,actions=[action]))
        if action in sum(ROLE_ACTIONS.values(),[]):
            fixture['agents'][0]['role']=None
            out.append(case('T3-ACT-002','candidates.action_absence',{'world':fixture,'actor':'a','action':action},
              [check('/result/matching_candidates',0)],variant=action+'_role',actions=[action]))
    for action in ['first_aid','treat_infection','prophylaxis','build_barricade','repair_barrier','eat']:
        fixture=deepcopy(old[action]['request']['setup']);fixture['agents'][0]['inventory']={r:0 for r in ['FOOD','MEDICAL_SUPPLY','MATERIAL']}
        out.append(workflow('T3-ACT-002','candidates.action_absence',{'world':fixture,'actor':'a','action':action},
          {'matching_candidates':0},variant=action+'_resources'))
    out.append(workflow('T3-ACT-003','candidates.templates',{'world':world(),'actor':'a','uncapped':True},
      {'move_durations':[.5,1,3],'wait_durations':[.5,1,3,5],'rest_durations':[1,3,5],'heading_count':16,'duplicate_intents':0}))
    out.append(case('T3-ACT-004','candidates.hidden_occupancy',{'world':world('Human','ENGINEER'),'hidden_occupancy':[False,True]},
      [close('/result/candidates_without','/result/candidates_with'),check('/result/hidden_queries',[])]))
    out.append(case('T3-ACT-005','candidates.cap',{'world':world('Human','ENGINEER'),'targets':150,'cap':128,'utility_metadata':1e9},
      [check('/result/count',[1,128],'between'),check('/result/lost_action_kinds',[]),check('/result/actions','wait','contains'),
       check('/result/used_utility_fields',[]),check('/result/dropped_count',[1,100000],'between')]))
    intent={'actor':'a','action':'move','parameters':{'duration':'1/3','path':[{'x':'10','y':'10','offset':'0'},
      {'x':'31/3','y':'10','offset':'1/3'}]},'observed_at':'2/3'}
    out.append(case('T3-ACT-006','candidates.roundtrip',{'intent':intent},[check('/result/decoded',intent)]))
    out.append(case('T3-ACT-007','candidates.replay_mapping',{'world':world(),'seed':1,'reverse':True,'regenerate_seed':2},
      [close('/result/original_probabilities','/result/aligned_probabilities'),close('/result/rollout_intents','/result/replay_intents'),
       check('/result/padded_probability',0)]))
    out.append(workflow('T3-ACT-008','candidates.neutrality',{'world':world(),'trap_legacy_tactical_generator':True,
      'variants':['healthy','infected','warrior','role_free']},
      {'tactical_generator_calls':[],'heuristic_feature_names':[],'role_prescribed_goals':[]}))
    out.append(case('T3-ACT-009','candidates.transform',{'world':world(),'rotation_degrees':90,'square_world':True},
      [close('/result/transformed_original','/result/rotated_candidates')]))
    out.append(case('T3-NET-001','model.parameter_ownership',{'roles':ROLES,'updated_species':'Human'},
      [different('/result/Human_before','/result/Human_after'),close('/result/Zombie_before','/result/Zombie_after'),
       check('/result/shared_species_parameters',{'Human':1,'Zombie':1}),check('/result/cross_species_shared_storage',[])]))
    out.append(case('T3-NET-002','model.memory_isolation',{'world':world(),'interleave':['a','ally','a','ally'],'seed':9},
      [close('/result/isolated','/result/interleaved'),check('/result/input_memory_mutations',[]),check('/result/shared_memory_objects',[])]))
    out.append(case('T3-NET-003','model.recurrent_replay',{'sequence_length':5,'burn_in':2,'padding':3,'seed':7},
      [close('/result/stepwise_valid','/result/replayed_valid'),check('/result/loss_steps',[2,3,4]),check('/result/cross_episode_gradients',[])]))
    out.append(workflow('T3-NET-004','model.team_recurrence',{'batches':[['a','b','c'],['a','c']],
      'boundaries':[0,2],'events':[{'time':1,'agent':'b','kind':'death'}]},
      {'team_advances':2,'team_resets':0,'actor_advance_counts':{'a':2,'b':1,'c':2}}))
    out.append(workflow('T3-NET-005','model.critic_isolation',{'critic_backward':True,'detach_actor_history':True,'forbid_critic_at_inference':True},
      {'actor_gradients_from_critic':[],'history_gradients_from_critic':[],'deployment_critic_reads':[]}))
    out.append(case('T3-NET-006','model.batch_equivalence',{'world':world(),'seeds':[5,7,11],'order':[2,0,1]},
      [close('/result/scalar','/result/aligned_batch'),close('/result/scalar_rng_consumption','/result/batch_rng_consumption')]))
    for failure in ['wrong_species','hidden_size','memory_envelope']:
        out.append(workflow('T3-NET-007','model.invalid_memory',{'failure':failure},
          {'error_category':'model_contract','memory_mutations':[]},variant=failure))
    return out
