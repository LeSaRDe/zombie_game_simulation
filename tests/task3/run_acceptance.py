"""Isolated, fail-closed Task 3 runner. Run with python -m tests.task3.run_acceptance."""
from __future__ import annotations
import argparse,contextlib,hashlib,importlib,json,multiprocessing,os,signal,sys,time,traceback
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]


def canonical(value):return json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+'\n'
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write_json(path,value):
    path=Path(path);temp=path.with_name(path.name+'.partial')
    temp.write_text(canonical(value));os.replace(temp,path)


def verify_sources(manifest=None):
    if manifest is None:
        manifest=json.loads((ROOT/'tests/task3/source_manifest.json').read_text())
        supplement=json.loads((ROOT/'tests/task3/normative_manifest.json').read_text())
        manifest['files'].update(supplement['files'])
    errors=[]
    for name,expected in manifest['files'].items():
        path=(ROOT/name).resolve()
        if ROOT not in path.parents or not path.is_file():errors.append(name+':missing')
        elif sha(path)!=expected:errors.append(name+':sha256')
    if errors:raise ValueError('source drift: '+', '.join(errors))
    return len(manifest['files'])


def _child(factory,request,context,allow_harness_double):
    """Only request/context cross this boundary; no assertion or answer catalog."""
    directory=Path(context['output_dir']);os.setsid()
    state={'status':'NOT_RUN','phase':'startup'};adapter=None
    try:
        with open(directory/'stdout.log','w') as stdout,open(directory/'stderr.log','w') as stderr,contextlib.redirect_stdout(stdout),contextlib.redirect_stderr(stderr):
            try:
                module_name,attribute=factory.split(':')
                module=importlib.import_module(module_name)
                constructor=getattr(module,attribute)
                if not callable(constructor):raise TypeError('adapter factory is not callable')
                adapter=constructor()
                marker=getattr(module,'CONFORMANCE_TEST_DOUBLE',False) or getattr(adapter,'CONFORMANCE_TEST_DOUBLE',False)
                harness=allow_harness_double and request['operation'].startswith('harness.')
                if marker and not harness:
                    state={'status':'ERROR','phase':'binding','error':'test doubles are forbidden as product adapters'}
                else:
                    state={'status':'ERROR','phase':'execution'}
                    if not callable(getattr(adapter,'execute',None)):raise TypeError('adapter has no execute(request, context) method')
                    response=adapter.execute(request,context)
                    write_json(directory/'response.json',response)
                    state={'status':'EXECUTED','phase':'execution'}
            except BaseException as exc:
                state['error']=f'{type(exc).__name__}: {exc}'
                state['traceback']=traceback.format_exc()
            finally:
                if adapter is not None and callable(getattr(adapter,'close',None)):
                    try:adapter.close()
                    except BaseException as exc:
                        state={'status':'ERROR','phase':'cleanup','error':f'{type(exc).__name__}: {exc}','traceback':traceback.format_exc()}
        write_json(directory/'child_state.json',state)
    except BaseException as exc:
        try:write_json(directory/'child_state.json',{'status':'ERROR','phase':'worker','error':str(exc),'traceback':traceback.format_exc()})
        except BaseException:pass


def process_group_alive(pgid):
    try:os.killpg(pgid,0);return True
    except ProcessLookupError:return False


def stop_group(process):
    diagnostics=[]
    if process.pid and process_group_alive(process.pid):
        try:os.killpg(process.pid,signal.SIGTERM)
        except ProcessLookupError:pass
        process.join(.1)
        if process_group_alive(process.pid):
            try:os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError:pass
    if process.is_alive():process.kill()
    process.join(1)
    if process.is_alive():diagnostics.append('worker could not be reaped')
    return diagnostics


def run_one(case,factory,directory,*,allow_harness_double=False,timeout=None):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=False)
    request=case['request'];write_json(directory/'request.json',request)
    if not factory:
        receipt={'id':case['id'],'family':case['family'],'status':'NOT_RUN','phase':'startup','error':'no adapter supplied'}
        write_json(directory/'receipt.json',receipt);return receipt
    context={'schema':'task3/context-v1','output_dir':str(directory.resolve()),'seed_namespace':'task3-v1'}
    process=multiprocessing.get_context('spawn').Process(target=_child,args=(factory,request,context,allow_harness_double))
    started=time.monotonic();process.start();process.join(timeout if timeout is not None else case['timeout_seconds'])
    receipt={'id':case['id'],'family':case['family'],'elapsed_seconds':time.monotonic()-started}
    if process.is_alive():
        receipt.update(status='TIMEOUT',phase='execution',error='case timeout',cleanup=stop_group(process))
    else:
        state=directory/'child_state.json'
        if state.exists():receipt.update(json.loads(state.read_text()))
        else:receipt.update(status='ERROR',phase='worker',error=f'worker exited {process.exitcode} without receipt')
        if process_group_alive(process.pid):
            receipt.update(status='ERROR',phase='cleanup',error='worker leaked child processes',cleanup=stop_group(process))
        if receipt['status']=='EXECUTED':
            from .assertions import ContractFailure,evaluate
            try:
                data=json.loads((directory/'response.json').read_text())
                evaluate(case,data,directory)
                receipt.update(status='PASS',phase='assertions')
            except (ContractFailure,KeyError,TypeError,ValueError,OverflowError) as exc:
                receipt.update(status='FAIL',phase='assertions',error=f'{type(exc).__name__}: {exc}')
    write_json(directory/'receipt.json',receipt);return receipt


def exit_code(receipts):
    statuses=[r['status'] for r in receipts]
    if not statuses:return 1
    if all(s=='NOT_RUN' for s in statuses):return 2
    if all(s=='PASS' for s in statuses):return 0
    return 1


def finalize(directory,report):
    directory=Path(directory);write_json(directory/'report.json',report)
    files={str(p.relative_to(directory)):{'sha256':sha(p),'size_bytes':p.stat().st_size}
           for p in sorted(directory.rglob('*')) if p.is_file() and p.name not in {'evidence_manifest.json','COMMITTED'}}
    manifest={'schema':'task3-evidence-v1','files':files,'report':'report.json'}
    write_json(directory/'evidence_manifest.json',manifest)
    (directory/'COMMITTED').write_text(sha(directory/'evidence_manifest.json')+'\n')
    return manifest


def verify_evidence(directory):
    directory=Path(directory);commit=directory/'COMMITTED';manifest_path=directory/'evidence_manifest.json'
    if not commit.is_file() or not manifest_path.is_file():raise ValueError('uncommitted evidence prefix')
    if commit.read_text().strip()!=sha(manifest_path):raise ValueError('evidence manifest hash mismatch')
    manifest=json.loads(manifest_path.read_text())
    if manifest.get('report') not in manifest.get('files',{}):raise ValueError('report is not committed')
    for name,meta in manifest['files'].items():
        p=(directory/name).resolve()
        if directory.resolve() not in p.parents or not p.is_file():raise ValueError('raw evidence missing/invalid '+name)
        if p.stat().st_size!=meta['size_bytes'] or sha(p)!=meta['sha256']:raise ValueError('raw evidence corrupted '+name)
    if any(p.name.endswith('.partial') for p in directory.rglob('*')):raise ValueError('uncommitted partial file')
    return len(manifest['files'])


def report_for(cases,selected,receipts,factory):
    from .suite import PROFILES
    profiles=sorted({c['profile'] for c in selected});omitted=sorted({c['family'] for c in cases}-{c['family'] for c in selected})
    return {'schema':'task3-report-v1','created_utc':datetime.now(timezone.utc).isoformat(),
      'adapter':factory,'selected_profiles':profiles,'selected_cases':len(selected),'selected_families':len({c['family'] for c in selected}),
      'available_cases':len(cases),'omitted_families':omitted,'omitted_profiles':sorted(PROFILES-set(profiles)),
      'counts':dict(Counter(r['status'] for r in receipts)),'exit_code':exit_code(receipts),'receipts':receipts,
      'suite_manifest_sha256':sha(ROOT/'tests/task3/source_manifest.json'),
      'scope':'all declared product cases' if len(cases)==len(selected) else 'partial selected scope',
      'full_product_qualified':False,'learned_capability_qualified':False,'scientific_emergence_qualified':False,
      'qualification_note':'Procedural acceptance results alone do not establish trained capability or scientific emergence. Full implementation requires all mandatory profiles and legacy regression evidence.'}


def main(argv=None):
    from .suite import audit,catalog,select_cases,PROFILES
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--adapter',help='module:factory; object must implement execute(request,context)')
    parser.add_argument('--profile',action='append',choices=sorted(PROFILES|{'all'}))
    parser.add_argument('--case',action='append',dest='ids')
    parser.add_argument('--output',required=True)
    parser.add_argument('--audit-only',action='store_true')
    args=parser.parse_args(argv);directory=Path(args.output)
    try:directory.mkdir(parents=True,exist_ok=False)
    except FileExistsError:
        print('ERROR: output already exists; evidence is never overwritten',file=sys.stderr);return 1
    try:
        verify_sources();cases=catalog();metadata=audit(cases);selected=select_cases(cases,args.profile,args.ids)
        write_json(directory/'selection.json',{'case_ids':[c['id'] for c in selected],'audit':metadata})
        receipts=[] if args.audit_only else [run_one(c,args.adapter,directory/'cases'/c['id']) for c in selected]
        report=report_for(cases,selected,receipts,args.adapter)
        if args.audit_only:report.update(exit_code=2,status='NOT_RUN',reason='audit-only; product never executed')
    except BaseException as exc:
        report={'schema':'task3-report-v1','status':'ERROR','phase':'audit','error':f'{type(exc).__name__}: {exc}',
                'traceback':traceback.format_exc(),'exit_code':1,'full_product_qualified':False}
    finalize(directory,report);verify_evidence(directory)
    print(canonical({k:report[k] for k in ['status','exit_code','selected_cases','selected_families','counts','scope','error'] if k in report}).strip())
    return report['exit_code']

if __name__=='__main__':raise SystemExit(main())
