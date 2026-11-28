"""I32 1,000-agent preparation, preview, admission and clean-stop qualification.

This checks initialization and startup, not the 1,800-second evolution. It owns
only the new output workspace. The managed worker has an in-memory sampler trap
to prove that prepared admission does not silently initialize a second time.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import time
from unittest.mock import patch


def guarded_worker(root, identity):
    from zombie_sim.application import RunWorker
    from zombie_sim.config import ConfigurationService
    calls = []
    def forbidden_sample(*args, **kwargs):
        calls.append("place")
        raise AssertionError("Prepared baseline attempted to sample again")
    directory = Path(root) / "runs" / identity
    try:
        with patch.object(ConfigurationService, "place", forbidden_sample):
            return RunWorker(root, identity).run()
    finally:
        (directory / "sampler-guard.json").write_text(json.dumps({"pid": os.getpid(), "sampler_calls": calls}) + "\n")


def wait_for(operation, *, description, timeout=120):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = operation()
        if result:
            return result
        time.sleep(.025)
    raise AssertionError("Timed out waiting for " + description)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def independent_geometry(state, config):
    agents = list(state["agents"].values())
    assert len(agents) == 1000
    assert Counter(a["type"] for a in agents) == {"Human": 800, "Zombie": 200}
    assert sum(bool(a.get("infection_episode")) for a in agents) == 20
    assert len(state["episodes"]) == 20
    role_counts = {kind: dict(Counter(a["role"] for a in agents if a["type"] == kind and a.get("role"))) for kind in ("Human", "Zombie")}
    assert role_counts["Human"] == config["population"]["human_roles"]
    assert role_counts["Zombie"] == config["population"]["zombie_roles"]
    minimum_pair = minimum_cross = math.inf
    for index, first in enumerate(agents):
        assert 0 <= first["x"] <= config["world"]["length"] and 0 <= first["y"] <= config["world"]["width"]
        for second in agents[index + 1:]:
            distance = math.hypot(first["x"] - second["x"], first["y"] - second["y"])
            minimum_pair = min(minimum_pair, distance)
            cross = first["type"] != second["type"]
            if cross:
                minimum_cross = min(minimum_cross, distance)
            assert distance >= (15 if cross else 2), (first["id"], second["id"], distance)
        for barrier in config["barriers"]:
            if barrier.get("type") == "Gate" and barrier.get("mode") != "CLOSED":
                continue
            x0, y0, x1, y1 = barrier["footprint"]
            assert not (x0 <= first["x"] <= x1 and y0 <= first["y"] <= y1), (first["id"], barrier["id"])
        if first["type"] == "Zombie":
            for shelter in config["shelters"]:
                x0, y0, x1, y1 = shelter["interior"]
                assert not (x0 < first["x"] < x1 and y0 < first["y"] < y1)
    totals = {resource: sum(a.get("inventory", {}).get(resource, 0) for a in agents)
              + sum(s.get("inventory", {}).get(resource, 0) for s in state["stockpiles"].values())
              for resource in ("FOOD", "MEDICAL_SUPPLY", "MATERIAL")}
    assert totals == {"FOOD": 600, "MEDICAL_SUPPLY": 280, "MATERIAL": 400}
    assert state["initialization"]["sampler"] == "conditional_relocation_v1"
    assert state["initialization"]["approximate"] is True and state["initialization"]["explicit_opt_in"] is True
    return {"agents": 1000, "pairs_checked": 499500, "cross_type_pairs": 160000,
            "minimum_pair_m": minimum_pair, "minimum_cross_type_m": minimum_cross,
            "role_counts": role_counts, "resources": totals, "infected": 20}


def check(output):
    from zombie_sim import application
    from zombie_sim.application import RunManager
    from zombie_sim.config import baseline_config, initialize_world
    from zombie_sim.engine import Simulation
    from zombie_sim.read_tasks import ReadPool
    from zombie_sim.server import ConfigurationHTTPController
    from zombie_sim.storage import History

    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    workspace = output / "workspace"
    report = {"status": "RUNNING", "scope": "Approved 1,000-agent initialization/preview/start/terminate; not a full-duration baseline",
              "workspace": str(workspace), "checks": [], "timings_seconds": {}}
    config = baseline_config()
    config["execution"]["workers"] = 1
    report["operational_choice"] = "One simulation worker; ontology geometry/population/resources, D5 settings, seed and horizon unchanged"
    (output / "configuration.json").write_text(json.dumps(config, indent=2) + "\n")
    manager = RunManager(workspace)
    readers = ReadPool(workspace, size=1)
    controller = ConfigurationHTTPController(manager.configuration, readers, preparations=manager.preparations, visualization=manager.visualization)
    run_id = None
    try:
        started = time.monotonic()
        direct_initial = initialize_world(config)
        report["timings_seconds"]["direct_initialization"] = time.monotonic() - started
        report["independent_initial_checks"] = independent_geometry(direct_initial, config)
        report["checks"].append("direct full-population initialization passes independent counts, roles, resources and 499500 pair distances")

        started = time.monotonic()
        preview = controller.prepare({"config": config, "include_view": True})
        report["timings_seconds"]["isolated_controller_preparation_and_preview"] = time.monotonic() - started
        assert preview["initialization_status"] == "ready" and len(preview["view"]["state"]["agents"]) == 1000
        artifact = manager.preparations.load(preview["artifact_id"], config)
        assert artifact.state == direct_initial
        assert list(artifact.state["agents"]) == list(direct_initial["agents"])
        assert manager.list_runs() == [] and manager.catalog.lease_count() == 0
        report["checks"].append("HTTP controller and real isolated reader produce identical initialized state and 1000-agent preview without admitting a run")
        with patch.object(readers, "call", side_effect=AssertionError("Recomputed accepted preparation")):
            reused = controller.prepare({"config": config, "artifact_id": artifact.artifact_id, "include_view": True})
        assert reused["artifact_id"] == preview["artifact_id"] and reused["view"]["state"] == preview["view"]["state"]
        report["checks"].append("second preview reuses the artifact without invoking a preparation reader")
        report["artifact_id"] = artifact.artifact_id
        report["initial_state_sha256"] = digest(direct_initial)
        report["sampler"] = direct_initial["initialization"]

        # Runtime setup changes some representation fields, so compare two real
        # initial history records, rather than normalizing arbitrary state keys.
        with Simulation(config, workers=1, run_id="baseline-reference") as reference:
            reference_initial = reference.history.state_at(revision=0)
            reference_initial.pop("run_id")
            reference_queue = reference.history.runtime_at(0)["queue"]
            assert reference.history.events(end=0, kind="random_draw") == []
        started = time.monotonic()
        with patch.object(application, "_run_worker", guarded_worker):
            created = manager.create(config, "i32-baseline-create", start=True, prepared_artifact_id=artifact.artifact_id)
        run_id = created["run_id"]
        report["run_id"] = run_id
        def start_receipt():
            result = manager.command_result("i32-baseline-create:start")
            return result if result["status"] != "pending" else None
        start_ack = wait_for(start_receipt, description="baseline start acknowledgement")
        assert start_ack["status"] == "applied", start_ack
        report["timings_seconds"]["managed_start"] = time.monotonic() - started
        report["start_receipt"] = start_ack
        started = time.monotonic()
        manager.command(run_id, "terminate", {"command_id": "i32-baseline-terminate"}, wait=False)
        def terminate_receipt():
            result = manager.command_result("i32-baseline-terminate")
            return result if result["status"] != "pending" else None
        terminate_ack = wait_for(terminate_receipt, description="baseline termination acknowledgement")
        assert terminate_ack["status"] == "applied", terminate_ack
        report["timings_seconds"]["terminate_ack"] = time.monotonic() - started
        wait_for(lambda: manager.workers.resource_status(manager._row(run_id))["cleanup_complete"], description="baseline worker cleanup")
        report["timings_seconds"]["terminate_cleanup"] = time.monotonic() - started
        report["terminate_receipt"] = terminate_ack
        directory = workspace / "runs" / run_id
        guard = json.loads((directory / "sampler-guard.json").read_text())
        assert guard["sampler_calls"] == []
        report["checks"].append("managed start succeeds with an in-memory sampler trap proving no second sampling; termination and worker cleanup complete")
        with closing(History(directory / "run.sqlite", read_only=True)) as history:
            initial = history.state_at(revision=0)
            assert initial.pop("run_id") == run_id
            assert initial == reference_initial
            assert history.runtime_at(0)["queue"] == reference_queue
            assert history.events(end=0, kind="random_draw") == []
            audit = history.get_metadata("initialization_preparation")
            assert audit["artifact_id"] == artifact.artifact_id
            assert audit["seed"] == config["seed"]
            report["history_initial_state_sha256"] = digest(initial)
            report["initial_runtime_queue_sha256"] = digest(reference_queue)
        manifest = json.loads((directory / "manifest.json").read_text())
        assert manifest["initialization_preparation"]["artifact_id"] == artifact.artifact_id
        assert manager.catalog.lease_count() == 0
        assert manager._row(run_id)["status"] == "terminated"
        report["checks"].append("managed initial ledger equals directly initialized reference apart from run identity, all initial queue serials/payloads match, initial random draws are empty, and manifest/history identify reuse")
        report["status"] = "PASS"
    except BaseException as error:
        report["status"] = "FAIL"
        report["error"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        try:
            if run_id is not None and manager._row(run_id)["status"] not in {"terminated", "completed", "failed"}:
                manager.command(run_id, "terminate", {"command_id": "i32-baseline-finally"}, wait=False)
                wait_for(lambda: manager.workers.resource_status(manager._row(run_id))["cleanup_complete"], description="finally cleanup")
            readers.close()
            report["reader_cleanup"] = readers.status()
            report["remaining_worker_leases"] = manager.catalog.lease_count()
        finally:
            manager.close()
            report["owned_processes_exited"] = all(not process.is_alive() for process in manager.processes.values())
            (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"status": report["status"], "checks": len(report["checks"]), "output": str(output)}))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    check(parser.parse_args().output)
