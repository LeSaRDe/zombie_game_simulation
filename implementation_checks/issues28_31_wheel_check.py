"""Installed I28-I31 qualification, preserving all historical wheel assertions.

Run after build_verified_wheel.py and the final source freeze. The unchanged
OOP harness supplies isolated SDK, model-memory, service-pin and legacy runtime
continuation checks. This additive harness verifies the final frozen package,
all four protected model/SDK source files, and prior-runtime-v2 strict rejection.
No checkpoint, manifest, source pin or historical test is patched for this run.
"""
from __future__ import annotations
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def digest(data): return hashlib.sha256(data).hexdigest()


def command(args, output, *, cwd=None, env=None):
    result = subprocess.run(args,cwd=cwd,env=env,text=True,capture_output=True)
    output.with_suffix('.stdout.txt').write_text(result.stdout)
    output.with_suffix('.stderr.txt').write_text(result.stderr)
    output.with_suffix('.command.json').write_text(json.dumps({'command':args,'cwd':str(cwd),
        'returncode':result.returncode},indent=2)+'\n')
    if result.returncode:
        raise RuntimeError(f'Qualification failed ({result.returncode}): {args!r}\n{result.stderr}')
    return result


PRIOR_V2_CHECK = r'''
import json,sys
from pathlib import Path
import zombie_sim
from zombie_sim import Simulation
root=Path(sys.argv[1]);package=Path(sys.argv[2]);report=Path(sys.argv[3])
assert Path(zombie_sim.__file__).resolve().is_relative_to(package)
config={'agents':[{'id':'h','type':'Human','x':10,'y':10}],
        'decision_mode':'scripted','seed':29128,'horizon':3,'execution':{'workers':1}}
with Simulation(config,history_path=root/'prior-v2.sqlite',run_id='prior-v2-installed-qualification') as sim:
    sim.advance_until('1/2',return_snapshot=False)
    saved=sim.checkpoint(root/'prior-v2.json')
    payload=sim.serialize()
    assert payload['schema']=='zombie-sim/runtime-v2'
    with Simulation.restore(saved,history_path=root/'prior-v2-original-continuation.sqlite') as resumed:
        sim.advance_until(1,return_snapshot=False);resumed.advance_until(1,return_snapshot=False)
        assert sim.snapshot()==resumed.snapshot()
        assert list(sim.events)==list(resumed.events)
report.write_text(json.dumps({'schema':payload['schema'],'implementation_manifest_sha256':payload['implementation_manifest']['sha256'],
    'source_package':str(Path(zombie_sim.__file__).parent),'own_checkpoint_strict_continuation':True},indent=2)+'\n')
'''


INSTALLED_V2_CHECK = r'''
import hashlib,json,sys
from pathlib import Path
import zombie_sim
from zombie_sim import Simulation
from zombie_sim.artifact_pins import ArtifactMismatch
root=Path(sys.argv[1]);result=Path(sys.argv[2])
installed=Path(zombie_sim.__file__).parent.resolve()
assert installed.is_relative_to(Path(sys.prefix))
assert not any('workspace/zombie_game_simulation' in name for name in sys.path)
checkpoint=root/'prior-v2.json'
owned=[checkpoint,checkpoint.with_suffix('.history.sqlite'),*checkpoint.with_suffix('.models').glob('*.json')]
before={str(path):hashlib.sha256(path.read_bytes()).hexdigest() for path in owned}
try:
    Simulation.restore(checkpoint,history_path=root/'must-not-restore-prior-v2.sqlite')
except ArtifactMismatch as error:
    assert error.component=='engine_implementation',(error.component,str(error))
    rejection={'component':error.component,'message':str(error)}
else:
    raise AssertionError('Different runtime-v2 implementation silently accepted')
after={str(path):hashlib.sha256(path.read_bytes()).hexdigest() for path in owned}
assert before==after
assert not (root/'must-not-restore-prior-v2.sqlite').exists()
result.write_text(json.dumps({'installed_package':str(installed),'prior_runtime_v2_rejected_strictly':rejection,
    'prior_checkpoint_and_model_artifacts_unchanged':before,'no_destination_ledger_created':True},indent=2)+'\n')
'''


def main():
    distribution=(ROOT/(sys.argv[1] if len(sys.argv)>1 else 'artifacts/issues28-31-fix/distribution')).resolve()
    packaging=json.loads((distribution/'wheel_verification.json').read_text())
    freeze_path=ROOT/'artifacts/issues28-31-fix/production-freeze.json'
    freeze=json.loads(freeze_path.read_text())
    frozen=freeze['files']
    mismatches=[]
    for name,value in packaging['packaged_sha256'].items():
        relative='src/'+name
        if relative not in frozen or frozen[relative]!=value:
            mismatches.append(relative)
    assert not mismatches,{'package_freeze_mismatches':mismatches,'freeze':str(freeze_path)}
    assert digest(Path(packaging['wheel']).read_bytes())==packaging['sha256']
    stage=Path(packaging['clean_staging'])
    historical=ROOT/'implementation_checks/oop_wheel_check.py'
    old_test_hash=digest(historical.read_bytes())
    # Reuse the original file, including every byte-identity and exact legacy
    # checkpoint assertion; policy-source compatibility is not waived.
    command([sys.executable,str(historical),str(distribution)],distribution/'historical-oop-wheel',cwd=ROOT)
    assert digest(historical.read_bytes())==old_test_hash
    sdk=json.loads((distribution/'isolated_sdk.json').read_text())
    (distribution/'historical-isolated-sdk.json').write_text(json.dumps(sdk,indent=2)+'\n')
    baseline=json.loads((ROOT/'artifacts/deep-oop-refactor/source-before.json').read_text())
    baseline=baseline.get('files',baseline)
    protected={}
    with zipfile.ZipFile(packaging['wheel']) as archive:
        for name in ('policies.py','learning.py','modeling.py','entities.py'):
            packaged=archive.read('zombie_sim/'+name)
            expected=baseline['src/zombie_sim/'+name]
            assert digest(packaged)==expected,name
            protected[name]={'sha256':expected,'matches_deep_oop_original':True}
    prior=distribution/'prior-v2-source'
    assert not prior.exists(),'Retain prior evidence; use a new distribution directory for a rerun'
    content=subprocess.check_output(['git','archive','HEAD','src/zombie_sim'],cwd=ROOT)
    archive=distribution/'prior-v2-source.tar';archive.write_bytes(content)
    with tarfile.open(fileobj=io.BytesIO(content)) as source:
        source.extractall(prior,filter='data')
    revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    (distribution/'prior-v2-source.json').write_text(json.dumps({'git_revision':revision,
        'archive_sha256':digest(content),'package':str(prior/'src/zombie_sim')},indent=2)+'\n')
    previous_script=stage/'check_prior_v2.py';previous_script.write_text(PRIOR_V2_CHECK)
    prior_env={**os.environ,'PYTHONPATH':str(prior/'src'),'PYTHONDONTWRITEBYTECODE':'1',
               'ZOMBIE_ONTOLOGY_DIR':str(ROOT/'ontology/formal_v0.1')}
    command([sys.executable,str(previous_script),str(stage),str(prior/'src/zombie_sim'),str(distribution/'prior-v2-original.json')],
            distribution/'prior-v2-original',cwd=stage,env=prior_env)
    isolated_script=stage/'check_installed_prior_v2.py';isolated_script.write_text(INSTALLED_V2_CHECK)
    isolated_env={key:value for key,value in os.environ.items() if key not in {'PYTHONPATH','PYTHONHOME','ZOMBIE_ONTOLOGY_DIR'}}
    command([packaging['python_executable'],'-I',str(isolated_script),str(stage),str(distribution/'installed-v2-rejection.json')],
            distribution/'installed-v2-rejection',cwd=stage,env=isolated_env)
    result={'status':'PASS','wheel':packaging['wheel'],'wheel_sha256':packaging['sha256'],
        'source_freeze':str(freeze_path),'source_freeze_sha256':digest(freeze_path.read_bytes()),
        'source_freeze_revision':freeze.get('revision'),'packaged_files_match_final_freeze':len(packaging['packaged_sha256']),
        'historical_oop_wheel_harness_unchanged_sha256':old_test_hash,'historical_oop_wheel_harness_passed':True,
        'protected_model_sdk_source_bytes':protected,'legacy_runtime_v1_exact_pinned_continuation':sdk['pre_refactor_bundle_exact_continuation'],
        'typed_model_codec_and_restart_backends':sdk['typed_model_codec_and_restart_backends'],
        'custom_services_and_restart_guard':sdk['custom_services_and_restart_guard'],
        'prior_runtime_v2_original_build_continuation':json.loads((distribution/'prior-v2-original.json').read_text()),
        'prior_runtime_v2_strict_rejection':json.loads((distribution/'installed-v2-rejection.json').read_text()),
        'semantic_differential_evidence':['artifacts/issues28-31-fix/i29/paired-comparison.json',
            'artifacts/issues28-31-fix/i29/worker-parity.json'],
        'compatibility':'Original policy/SDK pins retained. Legacy runtime-v1 checkpoint continues exactly; runtime-v2 from another build requires its original build. No automatic migration or pin bypass.'}
    (distribution/'issues28_31_sdk.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
