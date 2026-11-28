"""Run I32 GUI checks on a fresh owned HTTP service and audit its cleanup."""
from pathlib import Path
import argparse,json,os,socket,sqlite3,subprocess,sys,threading,time
sys.dont_write_bytecode=True
os.environ['PYTHONDONTWRITEBYTECODE']='1'
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from zombie_sim.server import create_app
import uvicorn

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);parser.add_argument('--engine',choices=['chromium','firefox','both'],default='both');args=parser.parse_args()
    output=Path(args.output).resolve();output.mkdir(parents=True,exist_ok=False)
    workspace=output/'workspace';app=create_app(workspace)
    listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen()
    url=f'http://127.0.0.1:{listener.getsockname()[1]}'
    server=uvicorn.Server(uvicorn.Config(app,log_level='error',timeout_graceful_shutdown=10))
    thread=threading.Thread(target=server.run,kwargs={'sockets':[listener]},daemon=True);thread.start()
    try:
        deadline=time.monotonic()+20
        while not server.started:
            if time.monotonic()>deadline:raise TimeoutError('Owned service startup')
            time.sleep(.025)
        env=dict(os.environ,NODE_PATH=str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules'))
        engines=['chromium','firefox'] if args.engine=='both' else [args.engine]
        for engine in engines:
            result=subprocess.run([str(ROOT/'.runtimeenv/bin/node'),str(ROOT/'gui/verify_issue32.cjs'),url,str(output),engine],env=env,text=True,capture_output=True,timeout=300)
            (output/(engine+'.stdout')).write_text(result.stdout);(output/(engine+'.stderr')).write_text(result.stderr)
            print(result.stdout,flush=True)
            if result.returncode:raise RuntimeError(engine+': '+result.stderr)
            from zombie_sim.storage import History
            evidence=json.loads((output/(engine+'.json')).read_text())['artifact_reuse']
            history=History(workspace/'runs'/evidence['run_id']/'run.sqlite',read_only=True)
            try:assert history.get_metadata('initialization_preparation')['artifact_id']==evidence['artifact_id']
            finally:history.close()
    finally:
        server.should_exit=True;thread.join(30)
        if thread.is_alive():raise RuntimeError('Owned service did not exit')
        listener.close()
        with sqlite3.connect((workspace/'manager.sqlite').as_uri()+'?mode=ro',uri=True) as c:
            leases=c.execute('select count(*) from worker_leases').fetchone()[0]
            runs=c.execute('select id,status from runs').fetchall()
        report={'owned_service_exited':True,'workspace':str(workspace),'leases':leases,'runs':runs,'readers':app.state.readers.status()}
        (output/'cleanup.json').write_text(json.dumps(report,indent=2)+'\n')
        if leases:raise AssertionError('Owned workers retained leases after service shutdown')
if __name__=='__main__':main()
