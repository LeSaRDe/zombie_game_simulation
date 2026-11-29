"""Application bindings: actual registry, engine, child processes and browser UI."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import io
import json
import multiprocessing
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tarfile
import threading
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]


def _files(directory):
    return [{"path": str(path.relative_to(directory)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
             "size_bytes": path.stat().st_size}
            for path in directory.rglob("*") if path.is_file() and not path.is_symlink()]


def _child(directory, name, program, *, source=None):
    script, result = directory / (name + ".py"), directory / (name + ".json")
    script.write_text("from pathlib import Path\nimport json\nif __name__ == '__main__':\n" +
                      "\n".join("    " + line for line in program.splitlines()) + "\n")
    environment = dict(os.environ, PYTHONPATH=str(source or ROOT / "src"), PYTHONDONTWRITEBYTECODE="1",
                       ZOMBIE_ONTOLOGY_DIR=str(ROOT / "ontology/formal_v0.1"))
    completed = subprocess.run([sys.executable, str(script), str(result)], cwd=ROOT, env=environment,
                               capture_output=True, text=True, timeout=100)
    (directory / (name + ".log")).write_text(completed.stdout + completed.stderr)
    if completed.returncode:
        raise RuntimeError(completed.stderr)
    return json.loads(result.read_text())


@contextmanager
def _server(directory):
    import uvicorn
    from zombie_sim.server import create_app
    application = create_app(directory / "workspace")
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    address = f"http://127.0.0.1:{listener.getsockname()[1]}"
    server = uvicorn.Server(uvicorn.Config(application, log_level="error", timeout_graceful_shutdown=2))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 20
        while not server.started:
            if time.monotonic() > deadline:
                raise TimeoutError("Application did not start")
            time.sleep(.01)
        yield address
    finally:
        server.should_exit = True
        thread.join(10)
        listener.close()
        if thread.is_alive():
            raise RuntimeError("Application thread did not stop")


def _assignments(inputs, directory):
    from zombie_sim.engine import Simulation
    from zombie_sim.modeling import ObjectDecisionModel
    from zombie_sim.entities import ActionIntent, Decision
    from zombie_sim.model_catalog import register_model
    from zombie_sim.policies import create_model
    species = inputs["default_species"]

    class CustomWait(ObjectDecisionModel):
        model_id = inputs["override"]
        applicable_types = (species,)

        def choose(self, observation, memory, rng):
            return Decision(ActionIntent(action="wait", parameters={"duration": "1"}), memory)

    class ConvertedWait(ObjectDecisionModel):
        model_id = inputs["conversion_zombie"]
        applicable_types = ("Zombie",)

        def choose(self, observation, memory, rng):
            return Decision(ActionIntent(action="wait", parameters={"duration": "1"}), memory)

    register_model(CustomWait.model_id, CustomWait)
    register_model(ConvertedWait.model_id, ConvertedWait)
    model_id = f"marl{species}/v1"
    config = {"horizon": 2, "seed": 197, "human_model": "marlHuman/v1", "zombie_model": "marlZombie/v1",
              "agents": [{"id": "a", "type": species, "x": 10, "y": 10},
                         {"id": "override", "type": species, "x": 40, "y": 40,
                          "model_assignment": {"model_id": CustomWait.model_id}}]}
    with_sim = Simulation(config, history_path=directory / "assignments.sqlite", workers=1)
    try:
        with_sim.advance_until("1/10", return_snapshot=False)
        default = with_sim.state["agents"]["a"]["model_assignment"]["model_id"]
        result = {"default_applicability": create_model(default).applicable_types[0],
                  "override_model": with_sim.state["agents"]["override"]["model_assignment"]["model_id"]}
    finally:
        with_sim.close()
    conversion = Simulation({"horizon": 2, "incubation_duration": 1, "zombie_model": ConvertedWait.model_id,
                             "agents": [{"id": "infected", "type": "Human", "x": 10, "y": 10, "infected": True}],
                             "decision_mode": "scripted"}, history_path=directory / "conversion.sqlite", workers=1)
    try:
        conversion.advance_until(1, return_snapshot=False)
        result["converted_model"] = conversion.state["agents"]["infected"]["model_assignment"]["model_id"]
    finally:
        conversion.close()
    return result


def _startup(directory):
    program = """
import sys
from zombie_sim.engine import Simulation
from zombie_sim.policies import create_model
config={'horizon':1,'seed':99,'human_model':'marlHuman/v1','zombie_model':'marlZombie/v1',
 'world':{'length':100,'width':100},'population':{'humans':4,'zombies':4},
 'execution':{'workers':2,'parallel_min_agents':1}}
sim=Simulation(config,history_path=Path(sys.argv[1]).with_suffix('.sqlite'),workers=2)
try:
 sim.advance_until(1,return_snapshot=False)
 decisions=list(sim.decisions)
 value={'worker_registered_species':[create_model('marl'+s+'/v1').applicable_types[0] for s in ('Human','Zombie')],
  'unexpected_fallbacks':[d for d in decisions if d.get('fallback_reason') or d.get('diagnostics',{}).get('fallback')],
  'decision_count':len(decisions),'execution':sim.execution_diagnostics()}
 Path(sys.argv[1]).write_text(json.dumps(value))
finally:sim.close()
"""
    return _child(directory, "fresh-workers", program)


def _cancel(inputs, directory):
    from zombie_sim.engine import Simulation
    from zombie_sim.marl.networks import RecurrentActor
    from zombie_sim.execution.preparation_control import PreparationControl
    pending, calls = [], []
    original = RecurrentActor.forward

    def interrupted(actor, *args, **kwargs):
        value = original(actor, *args, **kwargs)
        calls.append(actor.species)
        pending.append("cancelled")
        return value

    sim = Simulation({"horizon": 2, "human_model": "marlHuman/v1", "zombie_model": "marlZombie/v1",
                      "population": {"humans": inputs["actors"], "zombies": 0}, "world": {"length": 200, "width": 200}},
                     history_path=directory / "cancelled.sqlite", workers=1)
    before = len(list(sim.decisions))
    control = PreparationControl(lambda: pending[0] if pending else None, poll_interval=0)
    try:
        sim.run_status = "PAUSED"
        with patch.object(RecurrentActor, "forward", interrupted), control.activate(sim):
            sim.advance_until(1, max_events=1, return_snapshot=False, should_yield=lambda: bool(pending))
        result = {"published_partial_decisions": len(list(sim.decisions)) - before,
                  "terminal_receipt": control.request_id, "inference_calls": calls}
    finally:
        sim.close()
    result["leaked_workers"] = [p.pid for p in multiprocessing.active_children() if p.is_alive()]
    return result


def _legacy(inputs, directory):
    # Compare to the actual pre-Task3 committed implementation, not another call
    # through today's policy service under a different label.
    archive = subprocess.check_output(["git", "archive", "HEAD", "src/zombie_sim"], cwd=ROOT)
    reference = directory / "reference-runtime"
    reference.mkdir()
    with tarfile.open(fileobj=io.BytesIO(archive)) as source:
        source.extractall(reference, members=[m for m in source.getmembers() if m.isfile() and m.name.endswith(".py")], filter="data")
    # Both executables receive the same current normative inputs, including
    # provenance files; only implementation code comes from the old revision.
    (reference / "prompts").mkdir()
    for name in ("zombie_game_plans.md", "task_2_implementation_plan.md", "task_2_action_and_validation_matrix.md"):
        shutil.copy2(ROOT / "prompts" / name, reference / "prompts" / name)
    config = {"horizon": 4, "seed": 903, "human_model": inputs["models"][0], "zombie_model": inputs["models"][1],
              "world": {"length": 80, "width": 80}, "population": {"humans": 3, "zombies": 2}, "execution": {"workers": 1}}
    program = f"""
import sys
from zombie_sim.engine import Simulation
from zombie_sim.testing_workflows import _capture
sim=Simulation({config!r},history_path=Path(sys.argv[1]).with_suffix('.sqlite'),workers=1)
try:
 sim.advance_until(4,return_snapshot=False)
 value={{'events':_capture(sim,'semantic_history'),'state':_capture(sim,'semantic_snapshot')}}
 Path(sys.argv[1]).write_text(json.dumps(value))
finally:sim.close()
"""
    old = _child(directory, "legacy-reference", program, source=reference / "src")
    current = _child(directory, "current-runtime", program)
    return {"reference_events": old["events"], "current_events": current["events"],
            "reference_state": old["state"], "current_state": current["state"]}


def _interfaces(inputs, directory):
    from urllib.request import Request, build_opener, HTTPCookieProcessor
    from http.cookiejar import CookieJar
    draft = {"scenario": "interface-parity", "seed": 197, "horizon": 2,
             "world": {"length": 100, "width": 100}, "population": {"humans": 2, "zombies": 1},
             "human_model": inputs["human_model"], "zombie_model": inputs["zombie_model"]}
    path = directory / "scenario.json"
    path.write_text(json.dumps(draft))
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONDONTWRITEBYTECODE="1")
    command = subprocess.run([sys.executable, "-m", "zombie_sim.cli", "validate", str(path)], env=env,
                             cwd=ROOT, capture_output=True, text=True, timeout=30)
    (directory / "cli.log").write_text(command.stdout + command.stderr)
    if command.returncode:
        raise RuntimeError(command.stderr)
    cli = json.loads(command.stdout)["resolved"]
    with _server(directory) as url:
        opener = build_opener(HTTPCookieProcessor(CookieJar()))
        with opener.open(url + "/api/config", timeout=30) as response:
            response.read()
        request = Request(url + "/api/config/validate", data=json.dumps(draft).encode(), headers={"Content-Type": "application/json"})
        with opener.open(request, timeout=30) as response:
            api = json.load(response)["resolved"]
        script = directory / "interface.cjs"
        script.write_text("""
const {chromium}=require('playwright');
const fs=require('fs');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH||'/usr/bin/google-chrome',args:['--no-sandbox']});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(process.argv[2]);
  await page.getByTestId('config-edit-new').click();
  await page.getByText('Advanced configuration · JSON',{exact:true}).click();
  await page.getByLabel('Advanced configuration JSON').fill(fs.readFileSync(process.argv[3],'utf8'));
  await page.getByTestId('config-human_model').selectOption(process.argv[5]);
  await page.getByTestId('config-zombie_model').selectOption(process.argv[6]);
  const pending=page.waitForResponse(r=>r.url().endsWith('/api/config/validate')&&r.request().method()==='POST');
  await page.getByTestId('config-validate').click();
  const response=await pending;
  const body=await response.json();
  await page.waitForFunction(()=>{const button=document.querySelector('[data-testid="config-validate"]');return button&&!button.matches(':disabled');});
  const issues=await page.evaluate(()=>window.__zombieInspection.configuration.issues);
  if(issues.length)throw Error('GUI validation failed: '+JSON.stringify(issues));
  await page.getByTestId('model-selection').scrollIntoViewIfNeeded();
  await page.screenshot({path:process.argv[4]+'.png',fullPage:true});
  fs.writeFileSync(process.argv[4],JSON.stringify({body,page_errors:errors,selected:{human:await page.getByTestId('config-human_model').inputValue(),zombie:await page.getByTestId('config-zombie_model').inputValue()}}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
""")
        runtime = Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node"
        output = directory / "browser.json"
        browser_env = dict(env, NODE_PATH=str(runtime / "node_modules"))
        browser = subprocess.run([str(runtime / "bin/node"), str(script), url, str(path), str(output),
                                  inputs["human_model"], inputs["zombie_model"]], cwd=ROOT, env=browser_env,
                                 capture_output=True, text=True, timeout=90)
        (directory / "browser.log").write_text(browser.stdout + browser.stderr)
        if browser.returncode:
            raise RuntimeError(browser.stderr)
        gui = json.loads(output.read_text())
    def models(value):
        return {key: value[key] for key in ("human_model", "zombie_model")}
    return {"cli": models(cli), "api": models(api), "gui": models(gui["body"]["resolved"]), "page_errors": gui["page_errors"]}


def execute(request, context):
    operation, inputs = request["operation"], request["inputs"]
    directory = Path(context["output_dir"])
    directory.mkdir(parents=True, exist_ok=True)
    if operation == "serving.assignments":
        result = _assignments(inputs, directory)
    elif operation == "serving.worker_startup":
        result = _startup(directory)
    elif operation == "serving.cancel_batch":
        result = _cancel(inputs, directory)
    elif operation == "serving.legacy_regression":
        result = _legacy(inputs, directory)
    elif operation == "serving.interface_parity":
        result = _interfaces(inputs, directory)
    else:
        raise NotImplementedError(operation)
    (directory / "serving-facts.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    return {"result": result, "trace": [{"operation": operation, "implementation": "production"}], "artifacts": _files(directory)}
