"""Independent response assertions; expected values never enter an adapter request."""
import hashlib,json,math
from pathlib import Path
from tests.assertions import ContractFailure,assert_check,select,number,equal,OPERATORS as BASE_OPERATORS

OPERATORS=BASE_OPERATORS|{'tree_close'}
POSTCHECKS={'unique_decisions','training_trace','artifact_files','world_terminal'}

def tree_close(a,b,atol,rtol):
    if isinstance(a,dict) and isinstance(b,dict):
        return a.keys()==b.keys() and all(tree_close(a[k],b[k],atol,rtol) for k in a)
    if isinstance(a,list) and isinstance(b,list):
        return len(a)==len(b) and all(tree_close(x,y,atol,rtol) for x,y in zip(a,b))
    if isinstance(a,(int,float)) and not isinstance(a,bool) and isinstance(b,(int,float)) and not isinstance(b,bool):
        x,y=float(number(a)),float(number(b))
        return abs(x-y)<=atol+rtol*abs(y)
    return equal(a,b)

def finite_json(value):
    if isinstance(value,float) and not math.isfinite(value):raise ContractFailure('nonfinite JSON evidence')
    if isinstance(value,dict):
        for item in value.values():finite_json(item)
    if isinstance(value,list):
        for item in value:finite_json(item)

def assertion(data,spec):
    if spec['op']!='tree_close':return assert_check(data,spec)
    a,b=select(data,spec['path']),select(data,spec['other_path'])
    if len(a)!=1 or len(b)!=1:raise ContractFailure('tree comparison requires both paths')
    atol,rtol=float(number(spec['abs_tol'])),float(number(spec['rel_tol']))
    if min(atol,rtol)<0 or not tree_close(a[0],b[0],atol,rtol):raise ContractFailure('tree numeric comparison differs')

def artifact_files(data,directory):
    refs=data.get('artifacts')
    if not isinstance(refs,list) or not refs:raise ContractFailure('nonempty artifact references required')
    root=Path(directory).resolve()
    for ref in refs:
        if not isinstance(ref,dict) or not {'path','sha256','size_bytes'}<=set(ref):raise ContractFailure('malformed artifact reference')
        path=(root/ref['path']).resolve()
        if root not in path.parents or path.is_symlink() or not path.is_file():raise ContractFailure('invalid artifact path')
        raw=path.read_bytes()
        if len(raw)!=ref['size_bytes'] or hashlib.sha256(raw).hexdigest()!=ref['sha256']:raise ContractFailure('artifact bytes mismatch')

def postcheck(name,data,request,directory):
    result=data['result']
    if name=='artifact_files':return artifact_files(data,directory)
    if name=='unique_decisions':
        rows=result.get('decision_rows')
        if not isinstance(rows,list) or not rows:raise ContractFailure('decision ledger required')
        keys=[(x['world_id'],x['controller_id'],x['generation'],x['ordinal']) for x in rows]
        if len(keys)!=len(set(keys)):raise ContractFailure('duplicate controller decision')
        if any(number(x['end'])<number(x['start']) for x in rows):raise ContractFailure('negative elapsed controller time')
    elif name=='training_trace':
        trace=data.get('trace')
        if not isinstance(trace,list):raise ContractFailure('training trace required')
        steps=[x for x in trace if x.get('kind')=='optimizer_step']
        collects=[x for x in trace if x.get('kind')=='collection_complete']
        if not steps or not collects:raise ContractFailure('real collection and optimization evidence required')
        completed={x['generation']:i for i,x in enumerate(trace) if x.get('kind')=='collection_complete'}
        for i,x in enumerate(trace):
            if x.get('kind')=='optimizer_step' and (x['generation'] not in completed or completed[x['generation']]>=i):raise ContractFailure('optimization before completed collection')
        if result.get('adapter_type')!='production':raise ContractFailure('training evidence must originate in production')
    elif name=='world_terminal':
        t=number(result['final_time']); horizon=number(request['inputs']['horizon'])
        if not 0<=t<=horizon:raise ContractFailure('invalid world terminal time')
        if t<horizon and (result.get('terminal_reason')!='all_dead' or result.get('final_living_population')!=0):raise ContractFailure('world stopped before physical terminal')
    else:raise ContractFailure('unknown postcheck '+name)

def evaluate(case,data,directory):
    if not isinstance(data,dict) or not isinstance(data.get('result'),dict):raise ContractFailure('response needs a result object')
    finite_json(data)
    for spec in case['checks']:assertion(data,spec)
    for name in case['postchecks']:postcheck(name,data,case['request'],directory)
