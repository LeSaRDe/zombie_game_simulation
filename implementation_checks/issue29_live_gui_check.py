"""Live dense default-policy GUI progression; deliberately separate from paused render benchmarks."""
from pathlib import Path
import argparse, json, os, shutil, socket, subprocess, sys, threading, time
sys.dont_write_bytecode=True
os.environ['PYTHONDONTWRITEBYTECODE']='1'
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from zombie_sim.server import create_app
import uvicorn

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',default='artifacts/issues28-31-fix/gui/live-dense');args=parser.parse_args()
    output=Path(args.output).resolve();output.mkdir(parents=True,exist_ok=False)
    workspace=output/'workspace';workspace.mkdir()
    app=create_app(workspace)
    listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen()
    url=f'http://127.0.0.1:{listener.getsockname()[1]}'
    server=uvicorn.Server(uvicorn.Config(app,log_level='error',timeout_graceful_shutdown=5))
    thread=threading.Thread(target=server.run,kwargs={'sockets':[listener]},daemon=True);thread.start()
    try:
        deadline=time.monotonic()+15
        while not server.started:
            if time.monotonic()>deadline:raise TimeoutError('Owned server startup')
            time.sleep(.02)
        env=dict(os.environ,NODE_PATH=str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules'))
        node=shutil.which('node') or str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node')
        result=subprocess.run([node,str(ROOT/'gui/verify_issue29_live.cjs'),url,str(output),str(ROOT/'artifacts/current-issues-review/termination/config.json')],env=env,text=True,capture_output=True,timeout=300)
        (output/'browser.stdout').write_text(result.stdout);(output/'browser.stderr').write_text(result.stderr);print(result.stdout,flush=True)
        if result.returncode:raise RuntimeError(result.stderr)
    finally:
        server.should_exit=True;thread.join(30)
        if thread.is_alive():raise RuntimeError('Owned server did not exit')
        listener.close();(output/'cleanup.json').write_text(json.dumps({'owned_service_exited':True,'workspace':str(workspace)},indent=2)+'\n')
if __name__=='__main__':main()
