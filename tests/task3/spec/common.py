"""Fixture constructors and declarative checks; no simulator behavior."""
from copy import deepcopy
import hashlib,json

ROLES={'Human':[None,'DOCTOR','WARRIOR','SCOUT','ENGINEER'],
       'Zombie':[None,'TYRANT','RUNNER','SPITTER','SCREAMER']}
COMMON=['move','wait','rest','signal']
HUMAN=['melee','pickup','drop','transfer','eat','first_aid','open_gate','close_gate']
ZOMBIE=['claw','bite','feed','smash']
ROLE_ACTIONS={'DOCTOR':['treat_infection','prophylaxis'],'WARRIOR':['power_strike','guard'],
 'SCOUT':['recon','mark_target'],'ENGINEER':['build_barricade','repair_barrier'],
 'TYRANT':['rally','demolish'],'RUNNER':['dash'],'SPITTER':['spit'],'SCREAMER':['scream']}
ACTIONS=COMMON+HUMAN+ZOMBIE+sum(ROLE_ACTIONS.values(),[])


def agent(id='a',species='Human',role=None,**updates):
    a={'id':id,'type':species,'role':role,'life':80,'stamina':'80','x':'10','y':'10'}
    if species=='Human': a.update(hunger='40',inventory={'FOOD':2,'MEDICAL_SUPPLY':3,'MATERIAL':3})
    a.update(updates);return a


def world(species='Human',role=None):
    ally=agent('ally',species,x='11',inventory={'FOOD':0,'MEDICAL_SUPPLY':0,'MATERIAL':0})
    if species=='Zombie':ally.pop('inventory',None)
    return {'length':'100','width':'100','agents':[agent(species=species,role=role),ally,
      agent('enemy','Zombie' if species=='Human' else 'Human',x='10',y='11')],
      'stockpiles':[{'id':'stock','x':'9','y':'10','stock':{'FOOD':4,'MEDICAL_SUPPLY':4,'MATERIAL':4}}],
      'barriers':[],'remains':[]}


def check(path,value=None,op='eq',**kwargs):
    return {'path':path,'op':op,'value':value,**kwargs}


def equal(a,b): return check(a,op='same',other_path=b)

def close(a,b):return check(a,op='tree_close',other_path=b,abs_tol=1e-6,rel_tol=1e-5)

def different(a,b):return check(a,op='different',other_path=b)

def approx(path,value,tol='0.000001'):return check(path,value,'approx',abs_tol=tol)


def case(family,operation,inputs,checks,*,variant=None,profile='cpu-core',post=(),actions=(),description=''):
    group=family.split('-')[1]
    request={'schema':'task3/request-v1','operation':operation,'inputs':deepcopy(inputs)}
    return {'id':family+('.'+variant if variant else ''),'family':family,'requirements':[group],
      'sources':['prompts/task_3_test_case_matrix.md#'+group.lower(),
                 'prompts/task_3_testing_plan.md','prompts/task_3_decision_modeling_proposal.md'],
      'profile':profile,'request':request,'checks':checks,'postchecks':list(post),'actions':list(actions),
      'fixture_sha256':hashlib.sha256(json.dumps(request,sort_keys=True,allow_nan=False).encode()).hexdigest(),
      'timeout_seconds':180 if profile=='cpu-core' else 1800,'description':description or operation}


def workflow(family,operation,inputs,expected,*,profile='cpu-core',variant=None,post=()):
    return case(family,operation,inputs,[check('/result/'+k,v) for k,v in expected.items()],
                profile=profile,variant=variant,post=post)
