"""I30/I31 packaged-browser regressions in an owned disposable service/workspace."""
from pathlib import Path
import argparse, hashlib, json, os, shutil, socket, sqlite3, subprocess, sys, threading, time, uuid
sys.dont_write_bytecode = True
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from zombie_sim.engine import Simulation
from zombie_sim.storage import canonical
from zombie_sim.server import create_app
import uvicorn

def ledger_digest(path):
    with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as connection:
        content = '\n'.join(connection.iterdump())
    return hashlib.sha256(content.encode()).hexdigest()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',default='artifacts/issues28-31-fix/gui/verified');args=parser.parse_args()
    output=Path(args.output).resolve();output.mkdir(parents=True,exist_ok=False)
    workspace=output/'workspace';workspace.mkdir()
    for identity in ['replay-a','replay-b']:
        directory=workspace/'runs'/identity;directory.mkdir(parents=True)
        with Simulation({'preset':'small','horizon':20,'population':{'humans':2,'zombies':1},'execution':{'workers':1}},history_path=directory/'run.sqlite',decision_mode='scripted',run_id=identity,workers=1) as simulation:
            simulation.advance_until(20,return_snapshot=False)
            (directory/'manifest.json').write_text(canonical({'run_id':identity,'config':simulation.config,'status':'completed'}))
    before={identity:ledger_digest(workspace/'runs'/identity/'run.sqlite') for identity in ['replay-a','replay-b']}
    app=create_app(workspace)
    listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen()
    url=f'http://127.0.0.1:{listener.getsockname()[1]}'
    server=uvicorn.Server(uvicorn.Config(app,log_level='error',timeout_graceful_shutdown=5))
    thread=threading.Thread(target=server.run,kwargs={'sockets':[listener]},daemon=True);thread.start()
    try:
        deadline=time.monotonic()+15
        while not server.started:
            if time.monotonic()>deadline:raise TimeoutError('Owned service startup')
            time.sleep(.02)
        env=dict(os.environ,NODE_PATH=str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules'))
        node=shutil.which('node') or str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node')
        for engine in ['chromium','firefox']:
            result=subprocess.run([node,str(ROOT/'gui/verify_issue30_31.cjs'),url,str(output),engine],env=env,text=True,capture_output=True,timeout=180)
            (output/(engine+'.stdout')).write_text(result.stdout);(output/(engine+'.stderr')).write_text(result.stderr)
            print(result.stdout,flush=True)
            if result.returncode:raise RuntimeError(f'{engine}: {result.stderr}')
        after={identity:ledger_digest(workspace/'runs'/identity/'run.sqlite') for identity in before}
        assert before==after,(before,after)
        (output/'ledger-invariance.json').write_text(json.dumps({'passed':True,'before':before,'after':after,'scope':'Complete SQL dumps of both replay ledgers unchanged; includes decisions, random draws, events, runtime and receipts.'},indent=2)+'\n')
    finally:
        server.should_exit=True;thread.join(30)
        if thread.is_alive():raise RuntimeError('Owned service did not exit')
        listener.close();(output/'cleanup.json').write_text(json.dumps({'owned_service_exited':True,'workspace':str(workspace)},indent=2)+'\n')
if __name__=='__main__':main()
