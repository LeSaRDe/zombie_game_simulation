"""Durably record independent harness qualification, never product acceptance."""
import argparse,io,json,os,unittest
from pathlib import Path
from tests.task3.run_acceptance import finalize,verify_evidence


def main():
    from tests.task3.harness import test_harness
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);args=parser.parse_args()
    root=Path(args.output).resolve();root.mkdir(parents=True,exist_ok=False)
    os.environ['TASK3_HARNESS_ARTIFACT_ROOT']=str(root/'raw')
    stream=io.StringIO();suite=unittest.defaultTestLoader.loadTestsFromModule(test_harness)
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    (root/'unittest.log').write_text(stream.getvalue())
    (root/'mutation_report.json').write_text(json.dumps({'schema':'task3-mutations-v1','scope':'controlled output mutations of frozen assertions','mutants':test_harness.MUTATIONS,
      'gaps':'End-to-end product fault injections await completed production implementation; controlled assertion probes do not establish product correctness.'},indent=2)+'\n')
    report={'schema':'task3-harness-qualification-v1','tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
      'harness_families':8,'status':'PASS' if result.wasSuccessful() else 'FAIL','product_status':'NOT_RUN',
      'mutants_detected':sum(x['detected'] for x in test_harness.MUTATIONS),'mutants_total':len(test_harness.MUTATIONS),
      'qualification':'Harness mechanics and independent oracles only; no trained capability or product conformance claimed.'}
    finalize(root,report);verify_evidence(root);print(json.dumps(report,indent=2))
    if not result.wasSuccessful():print(stream.getvalue())
    return 0 if result.wasSuccessful() else 1
if __name__=='__main__':raise SystemExit(main())
