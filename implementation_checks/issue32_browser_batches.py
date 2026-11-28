"""Bounded groups of the unchanged supplied browser suite, with exact union audit.

Each test is executed by tests.run_acceptance.make_suite; this driver neither
replaces assertions nor changes requests. Reports retain original case hashes.
"""
from __future__ import annotations
import argparse,hashlib,importlib,json,os,sys,time,unittest
from pathlib import Path
sys.dont_write_bytecode=True
os.environ['PYTHONDONTWRITEBYTECODE']='1'
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'src'))
from tests.suite import load_cases
from tests.run_acceptance import make_suite,factory_from_spec
ADAPTER='zombie_sim.testing:create_adapter'

def digest(case):
    return hashlib.sha256(json.dumps(case,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def groups():
    cases=[case for case in load_cases() if case['tier']=='browser']
    special=['GUI_CONFIG_CLI_PARITY','GUI_PREVIEW_RNG_ISOLATION']
    result={'parity':[case for case in cases if case['id']==special[0]],'rng':[case for case in cases if case['id']==special[1]]}
    remaining=[case for case in cases if case['id'] not in special]
    for start in range(0,len(remaining),8):result[f'rest{start//8+1}']=remaining[start:start+8]
    assert len(cases)==38 and all(result.values()),'Original browser catalog changed; review grouping.'
    assert len({case['id'] for values in result.values() for case in values})==len(cases)
    return cases,result

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch');parser.add_argument('--output',type=Path);parser.add_argument('--merge',type=Path);parser.add_argument('--list',action='store_true');args=parser.parse_args()
    cases,batches=groups()
    if args.list:
        print(json.dumps({name:[case['id'] for case in values] for name,values in batches.items()},indent=2));return 0
    if args.merge:
        receipts=[];observed=[];expected={case['id']:digest(case) for case in cases}
        for name,selected in batches.items():
            path=args.merge/f'{name}.json';receipt=json.loads(path.read_text())
            assert receipt['batch']==name and receipt['case_ids']==[case['id'] for case in selected]
            assert receipt['status']=='PASS' and receipt['executed']==len(selected) and not receipt['failures'] and not receipt['errors'] and not receipt['skipped']
            for case_id,source_hash in receipt['source_case_hashes'].items():assert expected[case_id]==source_hash
            assert set(receipt['source_case_hashes'])==set(receipt['case_ids'])
            observed.extend(receipt['case_ids']);receipts.append({'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'executed':receipt['executed']})
        assert len(observed)==len(set(observed))==38 and set(observed)==set(expected)
        report={'status':'PASS','scope':'All unchanged supplied browser acceptance cases through the original runner and assertions','executed':38,'case_ids':observed,'source_case_hashes':expected,'batch_receipts':receipts}
        output=args.output or args.merge/'combined.json'
        with output.open('x') as stream:json.dump(report,stream,indent=2);stream.write('\n')
        print('PASS: exact union of all 38 browser cases; no duplicate or omitted case.');return 0
    if args.batch not in batches or args.output is None:parser.error('Specify --batch and a new --output file, or --merge.')
    if args.output.exists():parser.error('Report already exists; retain prior evidence and choose a new directory.')
    factory_from_spec(ADAPTER)
    if getattr(importlib.import_module(ADAPTER.partition(':')[0]),'CONFORMANCE_TEST_DOUBLE',False):raise RuntimeError('Test doubles cannot qualify this driver.')
    selected=batches[args.batch];started=time.monotonic()
    result=unittest.TextTestRunner(verbosity=2).run(make_suite(selected,ADAPTER,300))
    report={'status':'PASS' if result.wasSuccessful() and not result.skipped else 'FAIL','scope':'Original supplied browser cases with unchanged requests and assertions','batch':args.batch,'adapter':ADAPTER,'timeout_per_case_seconds':300,'case_ids':[case['id'] for case in selected],'source_case_hashes':{case['id']:digest(case) for case in selected},'executed':result.testsRun,'elapsed_seconds':time.monotonic()-started,'failures':[{'id':str(case),'traceback':error} for case,error in result.failures],'errors':[{'id':str(case),'traceback':error} for case,error in result.errors],'skipped':[{'id':str(case),'reason':reason} for case,reason in result.skipped]}
    if result.testsRun!=len(selected):report['status']='FAIL'
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x') as stream:json.dump(report,stream,indent=2);stream.write('\n')
    return 0 if report['status']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
