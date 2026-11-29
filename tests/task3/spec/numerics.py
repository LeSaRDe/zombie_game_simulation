"""Exact outcome and optimizer examples authored from the approved equations."""
import math
from .common import case,check,approx,equal,close,workflow
from ..oracles import math as ref


def cases():
    out=[]
    intervals=[{'start':0,'end':300,'Human':6,'Zombie':4},
               {'start':300,'end':450,'Human':5,'Zombie':5},
               {'start':450,'end':600,'Human':5,'Zombie':4}]
    for q in [0,.25,1]:
        expected=ref.population(intervals,n0=10,horizon=600,q=q)
        out.append(case('T3-TIME-001','reward.population',{'intervals':intervals,'n0':10,'horizon':600,'eta':.5,'q':q},
          [approx('/result/cohort/Human',.8),approx('/result/cohort/Zombie',.625),
           approx('/result/competition/Human',expected['competition']['Human']),
           approx('/result/competition/Zombie',expected['competition']['Zombie'])],variant='q'+str(q)))
    for beta in [0,math.log(2),1e-12]:
        spec={'rate':2,'elapsed':2,'beta':beta,'events':[{'id':'e1','offset':1,'value':4}]}
        value=ref.interval_reward(**spec)
        out.append(case('T3-TIME-004','reward.interval',spec,[approx('/result/reward',value,'0.000000001')],variant='beta'+str(beta)))
    out.append(case('T3-TIME-002','reward.partition',{'rate':2,'end':2,'beta':math.log(2),'splits':[1],
      'events':[{'id':'e','time':1,'value':4}]},[close('/result/whole','/result/split'),check('/result/event_ids',['e'])]))
    args={'rewards':[1,2,3],'values':[.4,.5,.6],'durations':[1,2,1],'beta':0,'tau':1/math.log(2)}
    for terminal in [True,False]:
        inputs={**args,'terminal':terminal,'bootstrap':.7};expected=ref.gae(**inputs)
        out.append(case('T3-TIME-003','returns.gae',inputs,
          [approx('/result/'+key+'/'+str(i),v,'0.000000001') for key,xs in expected.items() for i,v in enumerate(xs)],
          variant='terminal' if terminal else 'cutoff'))
    out.append(case('T3-TIME-005','reward.posthumous',{'n0':3,'horizon':10,'eta':.5,'alpha':.25,
      'initial':{'Human':2,'Zombie':1},'events':[{'id':'d','time':2,'kind':'death','agent':'a','species':'Human'}],
      'controller':{'agent':'a','species':'Human','start':0,'end':2}},
      [approx('/result/Human',17/30),approx('/result/Zombie',.5),approx('/result/individual',1/15),approx('/result/combined',53/120)]))
    for reason,individual,team in [('death',0,.7),('conversion',0,.7),('horizon',0,0),('cutoff',.3,.7)]:
        out.append(workflow('T3-TIME-006','returns.boundary',{'reason':reason,'individual_next':.3,'faction_next':.7},
          {'individual_bootstrap':individual,'faction_bootstrap':team},variant=reason))
    out.append(case('T3-TIME-007','reward.batch_multiplicity',{'world_intervals':intervals,'n0':10,'horizon':600,'actor_counts':[1,8]},
      [equal('/result/reward_one','/result/reward_eight'),check('/result/team_target_counts',[3,3])]))
    for event in ['cure','repeated_exposure','miss','healing','starvation_damage']:
        out.append(workflow('T3-TIME-008','reward.outcome_only',{'event':event,'Human_before':2,'Human_after':2,
         'Zombie_before':1,'Zombie_after':1,'elapsed':0}, {'discrete_reward':0},variant=event))
    out.append(case('T3-TIME-009','reward.population_scaling',{'n0':[10,100],'replication_factor':10,'alpha':[0,.25,1]},
      [equal('/result/self_to_ally_ratio_small','/result/self_to_ally_ratio_large'),
       check('/result/denominators',[10,100])]))
    logits=[math.log(2),math.log(3),100]
    out.append(case('T3-OPT-001','optimizer.categorical',{'logits':logits,'mask':[1,1,0],'selected':0},
      [approx('/result/probabilities/0',.4),approx('/result/probabilities/1',.6),check('/result/probabilities/2',0),
       approx('/result/log_probability',math.log(.4)),approx('/result/entropy',ref.categorical(logits,[1,1,0])['entropy'])],variant='masked'))
    out.append(workflow('T3-OPT-001','optimizer.categorical',{'logits':[0,0],'mask':[0,0]},
      {'error_category':'invalid_action_mask'},variant='all_masked'))
    for i,(r,a) in enumerate([(1.3,2),(.7,-2),(1.3,-2),(.7,2)]):
        out.append(case('T3-OPT-002','optimizer.surrogate',{'ratio':r,'advantage':a,'clip':.2},
          [approx('/result/surrogate',ref.surrogate(r,a)),approx('/result/actor_loss',-ref.surrogate(r,a))],variant=str(i)))
    out.append(case('T3-OPT-003','optimizer.gradient_probe',{'old_logits':[0,0],'new_logits':[0,0],'selected':0,
      'advantage':2,'clip':.2,'dtype':'float64'},[approx('/result/ratio',1),approx('/result/new_gradient/0',-1),
      approx('/result/new_gradient/1',1),check('/result/old_gradient',None),check('/result/advantage_gradient',None)]))
    out.append(case('T3-OPT-004','optimizer.adam_probe',{'parameter':1.,'gradient':2.,'lr':.001,'betas':[.9,.999],'eps':1e-8},
      [approx('/result/first_moment',.2),approx('/result/second_moment',.004),approx('/result/parameter',1-.001*2/(2+1e-8),'0.000000001')],variant='adam'))
    out.append(case('T3-OPT-004','optimizer.clip_gradient',{'gradient':[3.,4.],'max_norm':.5},
      [approx('/result/gradient/0',.3),approx('/result/gradient/1',.4),approx('/result/norm',.5)],variant='norm'))
    for xs,ys,suffix in [([1,2,4],[100,90,0],'mixed'),([1],[2],'single'),([1,1],[2,2],'constant')]:
        expected=ref.combined_advantages(xs,ys)
        out.append(case('T3-OPT-005','optimizer.advantage_mix',{'individual':xs,'team':ys,'alpha':.25},
         [approx('/result/'+key+'/'+str(i),v) for key,vs in expected.items() for i,v in enumerate(vs)],variant=suffix))
    out.append(workflow('T3-OPT-006','optimizer.sequence_schedule',{'episodes':[['a0','a1','a2'],['b0','b1']],
       'length':2,'burn_in':1,'minibatch_decisions':3},
       {'loss_row_ids':['a0','a1','a2','b0','b1'],'loss_row_count':5,'cross_controller_edges':[]}))
    out.append(workflow('T3-OPT-007','optimizer.loss_ownership',{'boundaries':['g0','g1'],'actor_boundary_ids':['g0','g0','g0','g1']},
       {'team_target_ids':['g0','g1'],'individual_target_boundary_ids':['g0','g0','g0','g1']}))
    for old,new,suffix in [([.5,.5],[.5,.5],'same'),([.4,.6],[.7,.3],'changed')]:
        out.append(case('T3-OPT-008','optimizer.kl',{'old_probabilities':old,'new_probabilities':new},
          [approx('/result/kl',ref.kl(old,new),'0.000000001')],variant=suffix))
    for kl,epochs in [(0.019,4),(.02,4),(.021,1)]:
        out.append(workflow('T3-OPT-008','optimizer.epoch_schedule',{'epoch_kl':[kl]*4,'max_epochs':4,'threshold':.02},
          {'epochs':epochs},variant='stop'+str(kl)))
    out.append(workflow('T3-OPT-009','optimizer.entropy_accounting',{'outcome_reward':1,'entropy':2,'coefficient':.01},
      {'reported_outcome_reward':1,'entropy_regularizer':.02},variant='accounting'))
    for field in ['loss','gradient','return']:
        out.append(workflow('T3-OPT-009','optimizer.nonfinite_probe',{'field':field,'value':{'$nonfinite':'nan'}},
          {'error_category':'nonfinite','published_artifacts':[]},variant=field))
    return out
