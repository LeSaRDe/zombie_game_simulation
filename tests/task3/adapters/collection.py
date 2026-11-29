"""Collector lifecycle fixtures run through actual world/rollout machinery."""
from collections import Counter,deque
from copy import deepcopy
from pathlib import Path
from fractions import Fraction
import json,math
from unittest.mock import patch


def settings():
    from zombie_sim.marl.config import MARLConfig
    return MARLConfig(decisions=4,rollout=4,epochs=1,minibatch=16,sequence_length=2,burn_in=0,buffer_limit=128,min_free_bytes=0)


def members(species='Human', count=1):
    return [{'id':('h' if species=='Human' else 'z')+str(i),'type':species,'life':100,'stamina':100,'x':10+i*5,'y':10 if species=='Human' else 50} for i in range(count)]


def controlled_rollout(setup, root, *, horizon=5, before=None, draws=None, learning_species=None, preferred=None, seed=31):
    import torch
    from zombie_sim import engine
    from zombie_sim.marl import collector
    from zombie_sim.marl.networks import RecurrentActor
    from zombie_sim.marl.candidates import NeutralCandidateGenerator
    from zombie_sim.testing import fixture_config
    from zombie_sim.storage import History
    torch.set_num_threads(1)
    with torch.random.fork_rng():
        torch.manual_seed(0);actors={s:RecurrentActor(s) for s in ['Human','Zombie']}
    real_sim=engine.Simulation;real_generate=NeutralCandidateGenerator.generate;real_draw=collector._draw
    real_batch=real_sim.next_decision_batch;targets=deque();eligible=[];ready=[]
    def construct(*a,**k):
        with patch.object(engine,'Simulation',new=real_sim):sim=real_sim(*a,**k)
        if draws:sim.inject_random_values(draws)
        if before:before(sim)
        return sim
    def batch(sim):
        observations=real_batch(sim)
        for o in observations:
            aid=o['self_state']['id'];eligible.append((str(sim.time),aid));ready.append(deepcopy(o))
        return observations
    def generate(generator,observation,memory=None,rng=None):
        candidates=real_generate(generator,observation,memory,rng)
        wanted=preferred(observation) if preferred else {'action':'wait','parameters':{'duration':1}}
        indexes=[]
        for index,candidate in enumerate(candidates):
            intent=candidate.intent.to_record()
            if intent['action']==wanted['action'] and all(intent.get('parameters',{}).get(k)==v or str(intent.get('parameters',{}).get(k))==str(v) for k,v in wanted.get('parameters',{}).items()):indexes.append(index)
        targets.append(indexes[0] if indexes else None);return candidates
    def choose(logs,rng):
        index=targets.popleft()
        if index is None:return real_draw(logs,rng)
        probabilities=[math.exp(float(x)) for x in logs]
        value=(sum(probabilities[:index])+.5*probabilities[index])/sum(probabilities)
        class Draw:
            def random(self):return value
        return real_draw(logs,Draw())
    config=fixture_config(setup,{'horizon':horizon,'decision_mode':'scripted'})
    with patch.object(engine,'Simulation',new=construct),patch.object(real_sim,'next_decision_batch',new=batch),patch.object(NeutralCandidateGenerator,'generate',new=generate),patch.object(collector,'_draw',new=choose):
        rollout=collector.collect_episode(config,actors,output_dir=root,settings=settings(),training_species=learning_species,seed=seed)
    history=History(rollout.history_path,read_only=True)
    try:snapshot=history.state_at();events=history.events()
    finally:history.close()
    with rollout.open() as store:
        policy=[{'time':row['time'],'agent':row['agent'],'controller':json.loads(row['controller']),**json.loads(row['data'])} for row in store.rows('SELECT * FROM policy_decisions ORDER BY id')]
        controllers=[dict(row) for row in store.rows('SELECT * FROM controllers')]
        decisions=[dict(row) for row in store.rows('SELECT * FROM decisions ORDER BY id')]
        populations=[dict(row) for row in store.rows('SELECT * FROM population ORDER BY time')]
        assignments=store.get_meta('behavior_assignments')
    keys=Counter();ledger=[]
    for row in decisions:
        key=json.loads(row['controller']);ordinal=keys[row['controller']];keys[row['controller']]+=1
        ledger.append({'world_id':key['run_id'],'controller_id':key['agent_id'],'generation':key['generation'],'ordinal':ordinal,'start':row['time'],'end':row['end']})
    return {'rollout':rollout,'snapshot':snapshot,'events':events,'policy':policy,'controllers':controllers,'decisions':decisions,
            'decision_rows':ledger,'population':populations,'assignments':assignments,'eligible':eligible,'ready':ready}


def execute(request,context):
    op=request['operation'];p=request['inputs'];root=Path(context['output_dir'])
    if op in ('collector.drain','collector.stale_shard'):
        from .collection_accounting import execute as accounting
        return accounting(request,context)
    if op=='collector.batch_order':
        results=[]
        for n,order in enumerate(p['orders']):
            world=deepcopy(p['world']);world['agents']=sorted(world['agents'],key=lambda x:order.index(x['id']))
            world['stockpiles'][0].update(x=10.5,y=10,stock={p['contention']['resource']:p['contention']['quantity']})
            def preferred(obs):return {'action':'pickup','parameters':{'resource_type':p['contention']['resource'],'quantity':1}} if obs['self_state']['type']=='Human' else {'action':'wait','parameters':{'duration':1}}
            got=controlled_rollout(world,root/str(n),horizon=1,preferred=preferred)
            observations=sorted(got['ready'],key=lambda o:(float(Fraction(str(o['time']))),o['self_state']['id']))
            final=got['snapshot']
            # Run/output handles are provenance; compare physical state plus assignments.
            physical={k:final[k] for k in ['agents','stockpiles','barriers','remains','reservations','episodes']}
            results.append((observations,physical))
        value={'observations_forward':results[0][0],'observations_reverse':results[1][0],'world_forward':results[0][1],'world_reverse':results[1][1]}
    elif op=='collector.roster':
        agents=[]
        for species,roles in p['roles'].items():
            for role in roles:agents.append({'id':'a'+str(len(agents)),'type':species,'role':role,'life':1 if len(agents)==1 else 100,'stamina':100,'x':10+len(agents)*8,'y':10})
        for agent in agents:
            if agent['id'] in p['dies_at_2']:agent['hunger']=100
        def before(sim):
            for aid in p['initially_busy']:sim.submit_intents([{'id':'busy-'+aid,'actor':aid,'action':'wait','parameters':{'duration':1}}])
            for aid in p['dies_at_2']:sim._schedule(2,2,'starvation',aid,generation=0)
        got=controlled_rollout({'length':150,'width':100,'agents':agents},root/'roster',horizon=p['horizon'],before=before)
        actual=[(str(Fraction(str(x['time']))),x['agent']) for x in got['policy']]
        expected=[(str(Fraction(t)),aid) for t,aid in got['eligible']]
        value={'expected_eligible_from_ledger':sorted(expected),'collected_ids':sorted(actual),
          'dead_decisions':[x for x in actual if x[1] in p['dies_at_2'] and Fraction(x[0])>=2],
          'role_cases':len({(x['observation']['self_state']['type'],x['observation']['self_state'].get('role')) for x in got['policy']}),
          'decision_rows':got['decision_rows']}
    elif op=='collector.conversion':
        agents=members('Human')+members('Zombie');agents[0].update(id='a',role='WARRIOR',infection={'onset_at':0,'incubation_duration':p['conversion_at']})
        def before(sim):
            sim.submit_intents([{'id':'busy','actor':'a','action':p['busy_action'],'parameters':{'duration':3,'path':[{'x':10,'y':10,'offset':0},{'x':10.3,'y':10,'offset':3}]}}])
        got=controlled_rollout({'agents':agents,'length':100,'width':100},root/'conversion',horizon=4,before=before,learning_species=p['learning_species'])
        old=next(x for x in got['controllers'] if x['agent']=='a' and x['generation']==0)
        new=next(x for x in got['controllers'] if x['agent']=='a' and x['generation']==1)
        first=next(x for x in got['policy'] if x['agent']=='a' and x['controller']['generation']==1)
        observation=first['observation']['self_state'];memory=first['memory_before']
        busy=next(x for x in got['snapshot']['occurrences'].values() if x.get('intent_id')=='busy')
        assignment=observation['model_assignment']['model_id']
        value={'retired_species':old['species'],'new_species':new['species'],'new_role':observation.get('role'),
          'new_hidden':memory['hidden'],'new_model':p['zombie_model'] if assignment==got['assignments']['Zombie'] else assignment,
          'zombie_learning':any(json.loads(x['controller'])['agent_id']=='a' and json.loads(x['controller'])['generation']==1 for x in got['decisions']),
          'retired_active_action':None if busy['result']=='CANCELLED_BY_CONVERSION' else busy['id'],
          'reservations':list(got['snapshot']['reservations'])}
    elif op=='collector.temporary_extinction':
        agents=[{'id':'h','type':'Human','x':10,'y':10,'life':100,'stamina':100,'infection':{'onset_at':0,'incubation_duration':p['conversion_at']}},
                {'id':'z','type':'Zombie','x':11,'y':10,'life':1,'stamina':100}]
        def before(sim):sim.submit_intents([{'id':'kill','actor':'h','action':'melee','target':'z'}])
        got=controlled_rollout({'agents':agents,'length':100,'width':100},root/'extinction',horizon=p['horizon'],before=before,
          draws=[{'intent':'kill','channel':'hit','value':0}])
        times=[0,p['zombie_death_at'],p['conversion_at'],p['horizon']]
        counts=[next(x['zombies'] for x in reversed(got['population']) if x['time']<=time) for time in times]
        value={'world_end':got['rollout'].metrics['simulated_seconds'],'zombie_population_times':times,'zombie_populations':counts,
          'zombie_controller_generations':sum(x['species']=='Zombie' for x in got['controllers'])}
    elif op=='collector.treatment_deadline':
        agents=[{'id':'doctor','type':'Human','role':'DOCTOR','x':10,'y':10,'life':100,'stamina':100,'medical_skill':1,'treatment_duration':p['treatment_completion'],'inventory':{'MEDICAL_SUPPLY':3}},
                {'id':'patient','type':'Human','x':11,'y':10,'life':100,'stamina':100,'infection':{'onset_at':0,'incubation_duration':p['deadline']}}]
        def before(sim):sim.submit_intents([{'id':'treatment','actor':'doctor','action':'treat_infection','target':'patient'}])
        got=controlled_rollout({'agents':agents,'length':100,'width':100},root/'treatment',horizon=4,before=before)
        episode=next(iter(got['snapshot']['episodes'].values()))
        value={'episode_outcome':episode['outcome'],'identity_count':len(got['snapshot']['agents'])}
    elif op=='collector.lethal_bite':
        agents=[{'id':'z','type':'Zombie','x':10,'y':10,'life':100,'stamina':100},
                {'id':'h','type':'Human','x':11,'y':10,'life':p['target_life'],'stamina':100}]
        def before(sim):sim.submit_intents([{'id':'bite','actor':'z','action':'bite','target':'h'}])
        got=controlled_rollout({'agents':agents,'length':100,'width':100},root/'bite',horizon=3,before=before,
          draws=[{'intent':'bite','channel':'hit','value':p['hit_draw']},{'intent':'bite','channel':'infection','value':p['infection_draw']}])
        value={'target_status':got['snapshot']['agents']['h']['status'],'new_infection_episodes':len(got['snapshot']['episodes']),
          'zombie_enrollments':sum(x['agent']=='h' and x['species']=='Zombie' for x in got['controllers'])}
    elif op=='collector.terminal_rules':
        from zombie_sim.engine import Simulation
        from zombie_sim.testing import fixture_config
        from zombie_sim.marl.rewards import semi_markov_gae
        condition=p['condition'];agents=members('Zombie' if condition=='human_extinct' else 'Human')
        if condition=='all_dead':agents[0].update(life=1,hunger=100)
        sim=Simulation(fixture_config({'agents':agents,'length':100,'width':100},{'horizon':p['horizon'],'decision_mode':'scripted'}))
        try:
            if condition=='all_dead':sim._schedule(1,2,'starvation',agents[0]['id'],generation=0)
            sim.advance_until(p['horizon'] if condition=='horizon' else 1,return_snapshot=False)
            terminal=sim.run_status=='COMPLETED'
        finally:sim.close()
        bootstrap=semi_markov_gae([0],[0],[1],[1],[terminal])[1][0]
        value={'world_terminal':terminal,'individual_bootstrap':bootstrap}
    else:raise NotImplementedError(op)
    return {'result':value}
