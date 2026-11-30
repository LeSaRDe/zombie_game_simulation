#!/usr/bin/env python3
"""Candidate v3: verified memory-backend recovery and bounded GPU measurement.

Preparation artifact only until reviewed. Reuses four completed utility worlds,
the completed open serial world, and the same scarce world recollected after an
explicit user pause under a pinned verification-only recovery amendment. The
old recovery validation failure remains FAIL and fully charged. Measures
the matched parallel pair, both optimizers, and four inference-only conditions
on that same training pair. Main training and sealed evaluation scope is intact.
No command rewrites the failed original profile, retries failures, changes the
approved resource envelope, or assumes unmeasured compression savings.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
import fcntl
import hashlib
import json
import math
import multiprocessing
import os
from pathlib import Path
import random
import shutil
import signal
import sqlite3
import sys
import threading
import time
import zlib

from zombie_sim.marl._io import digest, file_digest, read_json, write_json
from zombie_sim.marl.config import MARLConfig
from zombie_sim.marl.experiments import FAMILIES, ScenarioSplits
from zombie_sim.marl.trajectories import EpisodeRollout, number, stable_seed

GIB = 1024 ** 3
CONDITIONS = ("utility-reference", "human-vs-utility", "zombie-vs-utility", "learned-pair")
REQUIRED_ROLES = {"Human:DOCTOR", "Human:WARRIOR", "Human:SCOUT", "Human:ENGINEER",
                  "Zombie:TYRANT", "Zombie:RUNNER", "Zombie:SPITTER", "Zombie:SCREAMER"}
DECLARATION_SHA256 = "bab4b802c5243678699f0b86a9b88bfc5262183ff500c544a1ad3ea2859b8245"
ORIGINAL_DRIVER_SHA256 = "ce7cad0ee5b4666bf741b1bd349c8f54c77bd15084754ce6b3804d1818db9132"
COLLECTION_SCRIPT_SHA256 = "5677332deb1cc9aedad78edd83abce7db57b57d400c8a18207b7b037945f3452"
OUTCOME_KEYS = ("scores", "actions", "outcomes", "role_decisions", "final_counts", "all_decisions", "learning_decisions")


def bytes_under(path):
    return sum(p.stat().st_size for p in Path(path).rglob("*") if p.is_file())


def emit(value):
    print(json.dumps(value, allow_nan=False), flush=True)


def tensor_digest(module):
    value = hashlib.sha256()
    for key, tensor in sorted(module.state_dict().items()):
        value.update(key.encode())
        value.update(tensor.detach().cpu().contiguous().numpy().tobytes())
    return value.hexdigest()


def execution_summary(metrics, *, require_neural):
    receipts = [row["execution"] for row in metrics]
    neural = [row for row in receipts if row["actual_devices"]]
    if require_neural and len(neural) != len(receipts):
        raise RuntimeError("Neural world has no observed execution placement")
    for receipt in neural:
        if set(receipt["actual_devices"].values()) != {"cuda:0"} or receipt["cuda_kernel_events"] <= 0:
            raise RuntimeError("Neural world lacks actual CUDA computation evidence")
        if not receipt["trace_path"] or not Path(receipt["trace_path"]).is_file():
            raise RuntimeError("CUDA trace is missing")
    overlaps = [(a["pid"], b["pid"]) for i, a in enumerate(receipts) for b in receipts[i + 1:]
                if a["pid"] != b["pid"] and max(a["started_unix"], b["started_unix"]) < min(a["finished_unix"], b["finished_unix"])]
    return {"worlds": len(receipts), "neural_worlds": len(neural),
            "pids": sorted({row["pid"] for row in receipts}), "overlapping_worker_pairs": overlaps,
            "cuda_kernel_events": sum(row["cuda_kernel_events"] for row in receipts),
            "peak_cuda_bytes_per_process": max((row["peak_cuda_bytes"] for row in receipts), default=0)}


class StudyBudgetExceeded(RuntimeError):
    pass


class Study:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.manifest = read_json(self.root / "study.json")
        if self.manifest["sha256"] != digest({k: v for k, v in self.manifest.items() if k != "sha256"}):
            raise ValueError("Study manifest was changed")
        for source in self.manifest.get("carried_usage", {}).get("sources", []):
            previous = Path(source["path"])
            if file_digest(previous / "study.json") != source["study_sha256"] or file_digest(previous / "ledger.json") != source["ledger_sha256"]:
                raise ValueError("A carried candidate's resource evidence changed")
        from zombie_sim.marl.checkpoint import source_pins
        if self.manifest["source_pins"] != source_pins() or self.manifest["driver_sha256"] != file_digest(__file__):
            raise ValueError("Study source changed; retain this candidate and prepare a new study")
        if self.manifest["recipe_sha256"] != file_digest(self.root / "recipe.json"):
            raise ValueError("Study recipe changed")
        self.splits = ScenarioSplits(self.manifest["split_manifest_path"])
        if self.splits.sha256 != self.manifest["split_manifest_sha256"]:
            raise ValueError("Study split manifest changed")
        self.recipe = read_json(self.root / "recipe.json")
        self.settings = MARLConfig.from_dict(self.recipe["marl"])
        from zombie_sim.marl.execution import configure_execution
        from zombie_sim.marl.checkpoint import environment
        configure_execution(self.settings.device, self.settings.cpu_threads)
        if self.manifest["environment"] != environment(self.settings.device):
            raise ValueError("Study GPU/Python/numerical environment changed")
        self.ledger_path = self.root / "ledger.json"
        self.ledger = read_json(self.ledger_path)
        os.environ["ZOMBIE_MARL_CATALOG"] = str(self.root / "catalog.json")
        if file_digest(self.root / "reused-evidence.json") != self.manifest["reused_evidence_sha256"]:
            raise ValueError("Reused-evidence receipt changed")
        self.reused = read_json(self.root / "reused-evidence.json")

    def spent_seconds(self):
        return self.manifest.get("carried_usage", {}).get("seconds", 0.) + sum(
            row.get("seconds", max(0., time.time() - row["started_unix"])) for row in self.ledger["attempts"])

    def resource_state(self):
        return {"seconds": self.spent_seconds(), "bytes": bytes_under(self.root) + self.manifest.get("carried_usage", {}).get("bytes", 0),
                "free_bytes": shutil.disk_usage(self.root).free}

    def guard(self, extra_seconds=0., extra_bytes=0):
        state = self.resource_state()
        limits = self.manifest["limits"]
        reasons = []
        if state["seconds"] + extra_seconds > limits["seconds"]:
            reasons.append("experiment time envelope")
        if state["bytes"] + extra_bytes > limits["bytes"]:
            reasons.append("retained study data envelope")
        if state["free_bytes"] - extra_bytes < limits["reserve_bytes"]:
            reasons.append("free disk reserve")
        if reasons:
            raise StudyBudgetExceeded("Resource admission refused: " + ", ".join(reasons))
        return state

    @contextmanager
    def phase(self, name, resume=False):
        """Charge failures and interrupt only this driver's own work at a limit."""
        lock = (self.root / "driver.lock").open("a")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.ledger = read_json(self.ledger_path)
        if any(a["status"] == "RUNNING" for a in self.ledger["attempts"]):
            raise ValueError("A previous attempt has no closing receipt; audit its charged time before continuing")
        previous = [a for a in self.ledger["attempts"] if a["phase"] == name]
        if previous and not resume:
            raise ValueError(f"Phase {name} already has an attempt; use --resume only for supported continuation")
        self.guard()
        row = {"phase": name, "attempt": len(previous) + 1, "status": "RUNNING",
               "started_unix": time.time(), "bytes_before": bytes_under(self.root)}
        self.ledger["attempts"].append(row)
        write_json(self.ledger_path, self.ledger)
        stop = threading.Event()
        failure = []
        old_handler = signal.getsignal(signal.SIGUSR1)

        def interrupt(_signal, _frame):
            for child in multiprocessing.active_children():
                child.terminate()
            raise StudyBudgetExceeded(failure[0] if failure else "Study resource limit exceeded")

        def watch():
            while not stop.wait(10):
                try:
                    self.guard()
                except StudyBudgetExceeded as error:
                    failure.append(str(error))
                    os.kill(os.getpid(), signal.SIGUSR1)
                    return

        signal.signal(signal.SIGUSR1, interrupt)
        monitor = threading.Thread(target=watch, daemon=True)
        monitor.start()
        try:
            yield
            self.guard()
            row["status"] = "PASS"
        except BaseException as error:
            row.update(status="FAIL", error={"type": type(error).__name__, "message": str(error)})
            raise
        finally:
            stop.set()
            monitor.join(timeout=15)
            signal.signal(signal.SIGUSR1, old_handler)
            row.update(finished_unix=time.time(), seconds=time.time() - row["started_unix"],
                       bytes_after=bytes_under(self.root))
            write_json(self.ledger_path, self.ledger)
            lock.close()

    def train_cases(self):
        return self.splits.load("train", purpose="profiling")

    def probe_cases(self):
        cases = self.train_cases()
        return [next(case for case in cases if case["family"] == family) for family in FAMILIES]

    def compact_cases(self):
        by_id = {case["instance_id"]: case for case in self.train_cases()}
        cases = [by_id[identity] for identity in self.reused["serial_case_ids"]]
        if digest(cases) != self.reused["serial_cases_sha256"]:
            raise ValueError("Compact training cases changed")
        return cases

    def verify_reuse(self):
        # Called inside charged phases. No sqlite connection to the original
        # trees is opened here: this cannot create/modify SQLite WAL/SHM files.
        for pin in self.reused["files"]:
            self.guard()
            verify_file_pin(pin)
        for tree in self.reused["trees"]:
            ignored = tuple(tree.get("ignored_suffixes", ()))
            names = sorted(str(p.resolve()) for p in Path(tree["path"]).rglob("*")
                           if p.is_file() and not p.name.endswith(ignored))
            if names != tree["files"]:
                raise ValueError("A reused evidence tree gained or lost files")

    def settings_for_training(self):
        options = self.settings.to_dict()
        cases = self.splits.load("train", purpose="training")
        options["scenarios"] = [{**c["scenario"], "family": c["family"], "stage": c["stage"], "split": "train"} for c in cases]
        for key, split in (("train_seeds", "train"), ("validation_seeds", "validation"), ("evaluation_seeds", "test")):
            options[key] = self.splits.manifest["partitions"][split]["seeds"]
        return options


def file_pin(path):
    path = Path(path).resolve()
    before = path.stat()
    checksum = file_digest(path)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError(f"Evidence changed while hashing: {path}")
    return {"path": str(path), "sha256": checksum, "bytes": after.st_size, "mtime_ns": after.st_mtime_ns}


def verify_file_pin(pin):
    if file_pin(pin["path"]) != pin:
        raise ValueError(f"Pinned evidence changed: {pin['path']}")


def immutable_metadata(path):
    # immutable=1 deliberately avoids even read-only SQLite's shared-memory
    # bookkeeping in the source study. The committed database must have no WAL.
    wal = Path(str(path) + "-wal")
    if wal.exists() and wal.stat().st_size:
        raise ValueError("Reusable SQLite has uncheckpointed WAL data")
    with sqlite3.connect(f"file:{Path(path).resolve()}?mode=ro&immutable=1", uri=True) as connection:
        return {key: json.loads(value) for key, value in connection.execute("SELECT key,value FROM metadata")}


def verify_final_history(directory, history_path):
    """Verify durable memory-backend history via its exact runtime checkpoint.

    MemoryStore+History legitimately leaves live_state empty. The authoritative
    durable state is History.state_at(revision), reconstructed from checked
    anchors/deltas and matched to the final runtime payload. No simulation,
    restore, model inference, SQLite writes, or history copying occurs here.
    """
    from zombie_sim.runtime import _digest, _validated_payload
    from zombie_sim.storage import History, exact_time
    directory, history_path = Path(directory).resolve(), Path(history_path).resolve()
    checkpoint = directory / "final.runtime.json"
    sidecar = directory / "final.runtime.history.sqlite"
    def identities():
        return {str(path): (path.stat().st_ino, path.stat().st_size, path.stat().st_mtime_ns, path.stat().st_ctime_ns)
                for path in (checkpoint, history_path, sidecar)}
    before = identities()
    envelope = read_json(checkpoint)
    document = envelope["document"]
    if document.get("schema") != "zombie-sim/checkpoint-v1" or _digest(document) != envelope.get("checksum"):
        raise ValueError("Final runtime checkpoint envelope is invalid")
    payload = document["payload"]
    attributes = _validated_payload(payload)
    revision = int(attributes["revision"])
    if (attributes.get("backend") != "memory" or int(document["ledger_revision"]) != revision
            or exact_time(attributes["time"]) != 600 or exact_time(attributes["horizon"]) != 600
            or exact_time(attributes["state"].get("time")) != 600):
        raise ValueError("Final runtime checkpoint differs from the complete memory-backend world")
    if (history_path != directory / "history.sqlite" or Path(payload["history_path"]).resolve() != sidecar
            or not sidecar.is_file() or file_digest(sidecar) != payload.get("history_sha256")):
        raise ValueError("Final runtime history sidecar is missing or changed")
    histories = []
    for path in (history_path, sidecar):
        wal = Path(str(path) + "-wal")
        if not path.is_file() or not path.stat().st_size or (wal.exists() and wal.stat().st_size):
            raise ValueError("Completed history must be present and fully checkpointed")
        connection = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
        reader = None
        try:
            head = connection.execute("SELECT revision,time_n,time_d,seconds FROM commits ORDER BY revision DESC LIMIT 1").fetchone()
            if not head or head[0] != revision or exact_time(f"{head[1]}/{head[2]}") != 600 or head[3] != 600:
                raise ValueError("Completed history head differs from the final checkpoint revision/time")
            reader = History(path, connection=connection, read_only=True)
            state = reader.state_at(revision=revision)
            state_sha256 = _digest(state)
            if state_sha256 != payload["state_sha256"]:
                raise ValueError("Reconstructed committed history differs from the final checkpoint state")
            histories.append({"path": str(path), "revision": revision, "seconds": 600,
                              "state_sha256": state_sha256, "sha256": file_digest(path)})
            cache = connection.execute("SELECT revision FROM live_state WHERE singleton=1").fetchone()
            histories[-1].update(time="600", live_state_revision=cache[0] if cache else None)
            histories[-1].pop("seconds")
            del state
        finally:
            if reader is not None:
                reader.close()
            connection.close()
    if before != identities():
        raise ValueError("Checkpoint/history evidence changed during read-only verification")
    return {"schema": "task3/final-history-verification-v1", "backend": "memory", "revision": revision,
            "time": "600", "state_sha256": payload["state_sha256"],
            "checkpoint": {"path": str(checkpoint), "sha256": file_digest(checkpoint), "envelope_checksum": envelope["checksum"],
                           "attributes_sha256": payload["attributes_sha256"], "state_sha256": payload["state_sha256"]},
            "history": histories[0], "sidecar": histories[1]}


def verified_episode(directory, case, settings, *, neural):
    directory = Path(directory).resolve()
    commit = read_json(directory / "rollout-commit.json")
    if commit.get("status") != "complete" or commit.get("file") != "rollout.sqlite":
        raise ValueError("Reusable world lacks a complete rollout commit")
    if file_digest(directory / "rollout.sqlite") != commit["sha256"]:
        raise ValueError("Reusable rollout differs from its original commit")
    metrics = read_json(directory / "episode.json")
    meta = immutable_metadata(directory / "rollout.sqlite")
    history = directory / "history.sqlite"
    history_wal = Path(str(history) + "-wal")
    if (not history.is_file() or not history.stat().st_size or Path(meta["history_path"]).resolve() != history
            or (history_wal.exists() and history_wal.stat().st_size)):
        raise ValueError("Reusable episode lacks its committed, checkpointed history file")
    checkpoint_proof = verify_final_history(directory, history)
    expected = settings.to_dict()
    expected["env_workers"] = 1 if neural else 2
    if digest(meta["settings"]) != digest(expected) or digest(meta["scenario"]) != digest(case["scenario"]):
        raise ValueError("Reusable episode settings/scenario differ from the source recipe/case")
    if (meta["status"] != "complete" or meta["termination_reason"] != "HORIZON" or meta["end_time"] != 600
            or meta["horizon"] != 600 or meta["n0"] != 32 or meta["seed"] != case["scenario"]["seed"]
            or meta["training_species"] != ("both" if neural else None)):
        raise ValueError("Reusable episode does not cover the declared complete world")
    for key in ("family", "stage", "instance_id", "split"):
        if meta["metadata"].get(key) != case[key] or metrics["metadata"].get(key) != case[key]:
            raise ValueError("Reusable episode identity differs from its declared training case")
    if metrics["horizon"] != 600 or metrics["simulated_seconds"] != 600 or metrics["n0"] != 32:
        raise ValueError("Reusable metric scope differs from committed metadata")
    if any(metrics.get(key) != value for key, value in meta["metrics"].items()):
        raise ValueError("External episode metrics differ from committed SQLite metrics")
    execution_summary([metrics], require_neural=neural)
    if neural and set(metrics["execution"]["actual_devices"]) != {"actor/Human", "actor/Zombie", "critic/Human", "critic/Zombie"}:
        raise ValueError("Serial reuse must include both actor and critic pairs")
    if not neural and metrics["execution"]["actual_devices"]:
        raise ValueError("Utility probe unexpectedly used neural behavior")
    for trace in metrics["execution"]["traces"]:
        if file_digest(trace["path"]) != trace["sha256"]:
            raise ValueError("Reusable execution trace changed")
    episode = EpisodeRollout(str(directory / "rollout.sqlite"), str(directory / "history.sqlite"), metrics, commit["sha256"])
    return episode, {**meta, "verified_final_history": checkpoint_proof}


def prepare(root, carry_from=None, reuse_driver="scripts/task3_gpu_study.py", recovery_amendment=None):
    """Prepare a fresh candidate without generating or reading held-out cases."""
    if not carry_from:
        raise ValueError("Compact v3 requires --carry-from candidate-02; it cannot reset the study budget")
    started = time.time()
    root, prior = Path(root).resolve(), Path(carry_from).resolve()
    if prior == root or prior in root.parents or root in prior.parents:
        raise ValueError("Candidate directories must be distinct and non-nested")
    old_manifest, old_ledger = read_json(prior / "study.json"), read_json(prior / "ledger.json")
    if old_manifest.get("sha256") != digest({k: v for k, v in old_manifest.items() if k != "sha256"}):
        raise ValueError("Prior candidate manifest changed")
    if any(row["status"] == "RUNNING" or "seconds" not in row for row in old_ledger["attempts"]):
        raise ValueError("Close and audit the prior attempt before preparing the reuse candidate")
    if not any(row["phase"] == "profile" and row["status"] == "FAIL" for row in old_ledger["attempts"]):
        raise ValueError("Expected the retained failed/incomplete four-case profile")
    if not any(row["phase"] == "probe" and row["status"] == "PASS" for row in old_ledger["attempts"]):
        raise ValueError("Prior utility probe phase did not complete")
    old_carried = old_manifest.get("carried_usage", {})
    sources = deepcopy(old_carried.get("sources", []))
    sources.append({"path": str(prior), "study_sha256": file_digest(prior / "study.json"),
                    "ledger_sha256": file_digest(prior / "ledger.json")})
    paths = [Path(source["path"]).resolve() for source in sources]
    if len(set(paths)) != len(paths) or any(a in b.parents for a in paths for b in paths if a != b):
        raise ValueError("Carried source directories overlap; cannot count their storage exactly once")
    for source, path in zip(sources, paths):
        if file_digest(path / "study.json") != source["study_sha256"] or file_digest(path / "ledger.json") != source["ledger_sha256"]:
            raise ValueError("Inherited source manifest or ledger changed")
        source["retained_bytes"] = bytes_under(path)
    carried = {"seconds": old_carried.get("seconds", 0.) + sum(row["seconds"] for row in old_ledger["attempts"]),
               "bytes": sum(source["retained_bytes"] for source in sources), "sources": sources,
               "accounting": "all prior ledger time once, all distinct retained candidate directories once; reused bytes are not copied"}
    if carried["bytes"] < old_carried.get("bytes", 0) + bytes_under(prior):
        raise ValueError("Prior retained storage disappeared; audit rather than reset resource usage")
    limits = {"seconds": 28800, "bytes": 150 * GIB, "reserve_bytes": 100 * GIB}
    expected_scope = {"agents": 32, "horizon": 600, "train": 32, "validation": 16, "test": 16,
                      "validation_worlds": 64, "heldout_worlds": 64, "training_seeds": [20261129]}
    if (old_manifest["limits"] != limits or old_manifest["scope"] != expected_scope
            or old_manifest["updates"] != 8 or old_manifest["conditions"] != list(CONDITIONS)):
        raise ValueError("Prior candidate scope differs from the approved unchanged study")
    root.mkdir(parents=True, exist_ok=False)
    ledger = {"schema": "zombie-sim/gpu-study-ledger-v1", "attempts": [
        {"phase": "prepare", "attempt": 1, "status": "RUNNING", "started_unix": started, "bytes_before": 0}]}
    write_json(root / "ledger.json", ledger, exclusive=True)
    # Remains available even if source verification fails before study.json can
    # be created. Such a preparation failure must be audited, never discarded.
    write_json(root / "preparation-source.json", {"carried_usage": carried, "limits": limits}, exclusive=True)

    def guard():
        if (carried["seconds"] + time.time() - started > limits["seconds"]
                or carried["bytes"] + bytes_under(root) > limits["bytes"]
                or shutil.disk_usage(root).free < limits["reserve_bytes"]):
            raise StudyBudgetExceeded("Preparation exceeded the unchanged global study envelope")

    try:
        guard()
        declaration_path = prior / "compact-measurement-declaration.json"
        if file_digest(declaration_path) != DECLARATION_SHA256:
            raise ValueError("Compact measurement declaration differs from the preregistered receipt")
        declaration = read_json(declaration_path)
        if (declaration["original_study_sha256"] != file_digest(prior / "study.json")
                or declaration["original_driver_sha256"] != ORIGINAL_DRIVER_SHA256
                or old_manifest["driver_sha256"] != ORIGINAL_DRIVER_SHA256
                or file_digest(reuse_driver) != ORIGINAL_DRIVER_SHA256):
            raise ValueError("Original study/driver provenance differs from the declaration")
        amendment_path = Path(recovery_amendment or prior / "serial-recovery-01-amendment.json").resolve()
        if amendment_path != prior / "serial-recovery-01-amendment.json":
            raise ValueError("Use the declared immutable serial-recovery-01 amendment in the source candidate")
        amendment = read_json(amendment_path)
        if (amendment.get("schema") != "task3/serial-recovery-amendment-v2" or amendment.get("status") != "PASS"
                or Path(amendment["declaration_path"]).resolve() != declaration_path
                or amendment["declaration_sha256"] != DECLARATION_SHA256
                or Path(amendment["original_study_path"]).resolve() != prior / "study.json"
                or amendment["original_study_sha256"] != file_digest(prior / "study.json")
                or amendment["cases"] != declaration["cases"]):
            raise ValueError("Recovery amendment does not preserve the original declared study/cases")
        recovery_attempt = amendment["recovery_phase"]
        if (recovery_attempt.get("phase") != "serial-recovery-01" or recovery_attempt.get("status") != "FAIL"
                or recovery_attempt not in old_ledger["attempts"] or "seconds" not in recovery_attempt
                or "finished_unix" not in recovery_attempt
                or recovery_attempt.get("error") != {"type": "ValueError", "message": "Recovery history lacks the final complete 600-second state"}):
            raise ValueError("Recovery amendment must retain the original closed collection/verification failure")
        if not (recovery_attempt["seconds"] > 0 and recovery_attempt["finished_unix"] > recovery_attempt["started_unix"]):
            raise ValueError("Recovery phase active timing is invalid")
        verification_attempt = amendment["verification_phase"]
        if (verification_attempt.get("phase") != "serial-recovery-verification-01" or verification_attempt.get("status") != "PASS"
                or verification_attempt not in old_ledger["attempts"] or "seconds" not in verification_attempt
                or "finished_unix" not in verification_attempt or verification_attempt["seconds"] <= 0
                or verification_attempt["started_unix"] < recovery_attempt["finished_unix"]
                or verification_attempt["finished_unix"] <= verification_attempt["started_unix"]):
            raise ValueError("A separate closed successful verification-only phase is required")
        failed_status_path = prior / "profile-recovery-01/run-status.json"
        failed_status = read_json(failed_status_path)
        if (failed_status.get("status") != "FAIL" or failed_status.get("phase") != "serial-recovery-01"
                or failed_status.get("error", {}).get("type") != recovery_attempt["error"]["type"]
                or failed_status.get("error", {}).get("message") != recovery_attempt["error"]["message"]):
            raise ValueError("Original failed recovery run-status must remain intact")
        old_recipe = read_json(prior / "recipe.json")
        if file_digest(prior / "recipe.json") != old_manifest["recipe_sha256"]:
            raise ValueError("Source recipe changed")
        old_settings = MARLConfig.from_dict(old_recipe["marl"])
        serial_settings = old_settings.to_dict()
        serial_settings["env_workers"] = 1
        if (amendment["settings_sha256"] != digest(serial_settings)
                or digest(amendment["settings"]) != digest(serial_settings)):
            raise ValueError("Recovered serial world changed the source collection settings")
        from zombie_sim.marl.checkpoint import source_pins, environment
        from zombie_sim.marl.execution import configure_execution
        configure_execution(old_settings.device, old_settings.cpu_threads)
        if (old_manifest["source_pins"] != source_pins() or old_manifest["environment"] != environment(old_settings.device)
                or amendment["source_pins"] != old_manifest["source_pins"] or amendment["environment"] != old_manifest["environment"]):
            raise ValueError("Production source or numerical environment differs from reused evidence")
        splits = ScenarioSplits(prior / "splits/manifest.json")
        if splits.sha256 != old_manifest["split_manifest_sha256"]:
            raise ValueError("Source split manifest changed")
        cases = splits.load("train", purpose="profiling")
        utility_cases = [next(case for case in cases if case["family"] == family) for family in FAMILIES]
        serial_cases = utility_cases[:2]
        if [case["instance_id"] for case in serial_cases] != [row["instance_id"] for row in declaration["cases"]]:
            raise ValueError("Compact cases must be the first declared open/scarce cases")
        recovered_case = serial_cases[1]
        original_incomplete = prior / "profile/workers-1/episode-01-scarce"
        recovered_directory = prior / "profile-recovery-01/episode-01-scarce"
        if (amendment["case_id"] != recovered_case["instance_id"]
                or amendment["scenario_sha256"] != digest(recovered_case["scenario"])
                or amendment["seed"] != recovered_case["scenario"]["seed"]
                or Path(amendment["original_incomplete_episode"]).resolve() != original_incomplete
                or Path(amendment["completed_episode"]).resolve() != recovered_directory
                or not original_incomplete.is_dir() or (original_incomplete / "rollout-commit.json").exists()):
            raise ValueError("Recovery must preserve the interrupted scarce prefix and complete the same case in its fresh directory")
        original_probe = read_json(prior / "probe/report.json")
        if original_probe["status"] != "PASS" or original_probe["exposure"]["status"] != "PASS" or not all(original_probe["exposure"]["checks"].values()):
            raise ValueError("All four utility families must retain their successful actual exposure evidence")
        if len(original_probe["episodes"]) != 4:
            raise ValueError("Original utility probe has incomplete coverage")
        network_path = Path(declaration["frozen_networks"]).resolve()
        if network_path != prior / "profile/frozen_networks.pt" or file_digest(network_path) != declaration["network_sha256"]:
            raise ValueError("Frozen profile networks changed")
        if Path(amendment["network_path"]).resolve() != network_path or amendment["network_sha256"] != declaration["network_sha256"]:
            raise ValueError("Recovery changed the frozen profile weights")
        files, trees, utility, serial, serial_metadata = {}, [], [], [], []

        def pin(path):
            guard()
            value = file_pin(path)
            files[value["path"]] = value

        def pin_tree(path, ignored_suffixes=()):
            names = sorted(str(p.resolve()) for p in Path(path).rglob("*")
                           if p.is_file() and not p.name.endswith(ignored_suffixes))
            trees.append({"path": str(Path(path).resolve()), "files": names, "ignored_suffixes": list(ignored_suffixes)})
            for name in names:
                pin(name)

        for path in (prior / "study.json", prior / "ledger.json", prior / "recipe.json", declaration_path,
                     splits.path, splits.path.parent / splits.manifest["partitions"]["train"]["file"],
                     prior / "probe/report.json", network_path, Path(reuse_driver), prior / "catalog.json", amendment_path,
                     failed_status_path):
            pin(path)
        for prefix in ("intent", "verification_intent", "receipt", "collection_script", "verification_script"):
            path = Path(amendment[prefix + "_path"]).resolve()
            if file_digest(path) != amendment[prefix + "_sha256"]:
                raise ValueError(f"Recovery {prefix} provenance changed")
            pin(path)
        if amendment["collection_script_sha256"] != COLLECTION_SCRIPT_SHA256:
            raise ValueError("Amendment changed the source of the retained failed collection")
        intent, recovery_receipt = read_json(amendment["intent_path"]), read_json(amendment["receipt_path"])
        verification_intent = read_json(amendment["verification_intent_path"])
        if (intent.get("schema") != "task3/serial-recovery-intent-v1" or intent.get("status") != "DECLARED_BEFORE_COLLECTION"
                or recovery_receipt.get("schema") != "task3/recovered-world-verification-receipt-v1"
                or recovery_receipt.get("status") != "VERIFIED_COMPLETE_PENDING_PHASE_CLOSE"
                or recovery_receipt["original_intent_sha256"] != amendment["intent_sha256"]
                or Path(recovery_receipt["original_intent_path"]).resolve() != Path(amendment["intent_path"]).resolve()
                or recovery_receipt["verification_intent_sha256"] != amendment["verification_intent_sha256"]
                or Path(recovery_receipt["verification_intent_path"]).resolve() != Path(amendment["verification_intent_path"]).resolve()
                or recovery_receipt.get("original_collection_status") != "FAIL" or not recovery_receipt.get("no_world_recollection")
                or not amendment.get("original_partial_preserved") or not amendment.get("prior_failures_retained")
                or not amendment.get("main_scope_unchanged") or not amendment.get("no_world_recollection")
                or digest(intent["original_partial_file_pins"]) != amendment["original_partial_tree_sha256"]):
            raise ValueError("Recovery intent, receipt and amendment provenance are inconsistent")
        if (verification_intent.get("schema") != "task3/recovered-world-verification-intent-v1"
                or verification_intent.get("status") != "DECLARED_BEFORE_VERIFICATION"
                or verification_intent.get("phase") != verification_attempt["phase"]
                or verification_intent["collection_phase"] != recovery_attempt
                or verification_intent["original_intent_sha256"] != amendment["intent_sha256"]
                or verification_intent["original_failed_run_status_sha256"] != file_digest(failed_status_path)
                or verification_intent["collection_script_sha256"] != COLLECTION_SCRIPT_SHA256
                or verification_intent["verification_script_sha256"] != amendment["verification_script_sha256"]
                or verification_intent["source_pins"] != old_manifest["source_pins"]
                or verification_intent["environment"] != old_manifest["environment"]
                or Path(verification_intent["completed_episode"]).resolve() != recovered_directory
                or not verification_intent.get("prior_failures_retained") or not verification_intent.get("no_world_recollection")
                or not (verification_attempt["started_unix"] <= verification_intent["declared_unix"]
                        <= recovery_receipt["verified_unix"] <= verification_attempt["finished_unix"])):
            raise ValueError("Separate verification-only intent/receipt does not match its charged PASS phase")
        # The recovery process pins all data/WAL and records an explicit full
        # inventory. SQLite SHM bytes are excluded as mutable reader bookkeeping.
        # SQLite databases, WAL, traces and other data remain byte/identity exact
        # and retain an exact inventory here as well.
        partial_before = {item["path"]: item for item in intent["original_partial_file_pins"] if not item["path"].endswith("-shm")}
        partial_after = {item["path"]: item for item in recovery_receipt["original_partial_file_pins_after"] if not item["path"].endswith("-shm")}
        current_partial_names = sorted(str(path.resolve()) for path in original_incomplete.rglob("*")
                                       if path.is_file() and not path.name.endswith("-shm"))
        if not partial_before or partial_before != partial_after or current_partial_names != sorted(partial_before):
            raise ValueError("Interrupted scarce prefix data inventory changed")
        if (intent["original_partial_file_inventory"] != recovery_receipt["original_partial_file_inventory_after"]
                or sorted(path for path in intent["original_partial_file_inventory"] if not path.endswith("-shm")) != sorted(partial_before)):
            raise ValueError("Recovery's historical partial-file inventory differs from its data pins")
        for path, before in partial_before.items():
            item_path = Path(path).resolve()
            if original_incomplete not in item_path.parents:
                raise ValueError("Original partial-file provenance points outside the retained prefix")
            guard()
            actual, stat = file_pin(item_path), item_path.stat()
            if (actual["sha256"] != before["sha256"] or actual["bytes"] != before["bytes"]
                    or actual["mtime_ns"] != before["mtime_ns"] or stat.st_ino != before["inode"] or stat.st_ctime_ns != before["ctime_ns"]):
                raise ValueError("Interrupted scarce prefix data changed after the recovery intent")
        pin_tree(original_incomplete, ignored_suffixes=("-shm",))
        for case, record in zip(utility_cases, original_probe["episodes"]):
            directory = Path(record["path"]).parent.resolve()
            if prior / "probe" not in directory.parents:
                raise ValueError("Utility evidence is outside its source probe")
            episode, _ = verified_episode(directory, case, old_settings, neural=False)
            if episode.to_record() != record:
                raise ValueError("Original probe report differs from its committed episode")
            utility.append(record)
            pin_tree(directory)
        for index, (case, declared) in enumerate(zip(serial_cases, declaration["cases"])):
            original_directory = Path(declared["episode"]).resolve()
            if original_directory != prior / "profile/workers-1" / f"episode-{index:02d}-{case['family']}":
                raise ValueError("Declared serial source directory differs from the fixed prefix")
            directory = original_directory if index == 0 else recovered_directory
            episode, metadata = verified_episode(directory, case, old_settings, neural=True)
            if index == 1:
                for filename, field in (("episode.json", "episode_json_sha256"), ("rollout-commit.json", "rollout_commit_sha256"),
                                        ("rollout.sqlite", "rollout_sha256"), ("history.sqlite", "history_sha256")):
                    if file_digest(directory / filename) != amendment[field]:
                        raise ValueError("Recovered completed episode differs from its immutable amendment")
                if (metadata["verified_final_history"] != amendment["checkpoint_verification"]
                        or metadata["verified_final_history"] != recovery_receipt["checkpoint_verification"]):
                    raise ValueError("Reconstructed final checkpoint/history proof differs from verification evidence")
                complete_before = {item["path"]: item for item in verification_intent["completed_file_pins"]}
                complete_after = {item["path"]: item for item in recovery_receipt["completed_file_pins_after"]}
                complete_names = sorted(str(path.resolve()) for path in directory.rglob("*") if path.is_file() and not path.name.endswith("-shm"))
                if (not complete_before or complete_before != complete_after or complete_names != sorted(complete_before)
                        or verification_intent["completed_file_inventory"] != recovery_receipt["completed_file_inventory_after"]):
                    raise ValueError("Recovered completed evidence inventory changed after verification")
                for name, before in complete_before.items():
                    guard()
                    path = Path(name).resolve()
                    actual, stat = file_pin(path), path.stat()
                    if (directory not in path.parents or actual["sha256"] != before["sha256"] or actual["bytes"] != before["bytes"]
                            or actual["mtime_ns"] != before["mtime_ns"] or stat.st_ino != before["inode"] or stat.st_ctime_ns != before["ctime_ns"]):
                        raise ValueError("Recovered completed evidence differs from verification-intent data pins")
            serial.append(episode.to_record())
            serial_metadata.append(metadata)
            pin_tree(directory)
        # The original rollout's actual configured actor assignments must point
        # to the same portable tensors as the frozen profile payload.
        import torch
        from zombie_sim.marl.model import MARLModel
        payload = torch.load(network_path, map_location="cpu", weights_only=True)
        catalog = {row["model_id"]: row for row in read_json(prior / "catalog.json")["models"]}
        actor_proofs = []
        for metadata in serial_metadata:
            for species in ("Human", "Zombie"):
                assignment = metadata["behavior_assignments"][species]
                configured = catalog[assignment]
                entry = catalog[configured["base_model_id"]]
                artifact = Path(entry["artifact"]).resolve()
                if (configured["parameters"]["device"] != "cuda:0" or prior / "profile-behavior" not in artifact.parents
                        or file_digest(artifact / "manifest.json") != entry["sha256"]):
                    raise ValueError("Recorded serial behavior artifact/device changed")
                model = MARLModel.load(artifact, parameters={"device": "cpu"})
                if any(not torch.equal(value.detach().cpu(), payload["actors"][species][key])
                       for key, value in model.actor.state_dict().items()):
                    raise ValueError("Serial behavior differs from frozen profile tensors")
                actor_proofs.append({"species": species, "assignment": assignment, "artifact": str(artifact),
                                     "manifest_sha256": entry["sha256"], "tensor_sha256": tensor_digest(model.actor)})
                if str(artifact) not in {tree["path"] for tree in trees}:
                    pin_tree(artifact)
        profile_attempt = next(row for row in reversed(old_ledger["attempts"]) if row["phase"] == "profile")
        commit_times = [Path(record["path"]).with_name("rollout-commit.json").stat().st_mtime_ns / 1e9 for record in serial]
        for record, commit_time, attempt in zip(serial, commit_times, (profile_attempt, recovery_attempt)):
            execution = record["metrics"]["execution"]
            if not (attempt["started_unix"] <= execution["started_unix"] < execution["finished_unix"] <= commit_time <= attempt["finished_unix"]):
                raise ValueError("Serial completion timestamp is outside its own recorded active collection phase")
            duration = record["metrics"]["wall_seconds"]
            if not (math.isfinite(duration) and 0 < duration <= attempt["seconds"] + 1):
                raise ValueError("Completed collector duration is inconsistent with its charged collection phase")
        serial_seconds = [record["metrics"]["wall_seconds"] for record in serial]
        amendment_timing = amendment["serial_timing"]
        if (amendment_timing["case_ids"] != [case["instance_id"] for case in serial_cases]
                or amendment_timing["collector_wall_seconds"] != serial_seconds
                or amendment_timing["active_serial_wall_seconds"] != sum(serial_seconds)
                or digest(amendment_timing["recovery_collection"]) != digest(recovery_receipt["recovery_collection"])
                or amendment_timing["recovery_collection"]["collector_wall_seconds"] != serial_seconds[1]
                or amendment_timing["recovery_collection"]["outer_stopwatch_available"] is not False
                or amendment_timing["recovery_collection"]["execution_started_unix"] != serial[1]["metrics"]["execution"]["started_unix"]
                or amendment_timing["recovery_collection"]["execution_finished_unix"] != serial[1]["metrics"]["execution"]["finished_unix"]
                or amendment_timing["recovery_collection"]["commit_mtime_unix"] != commit_times[1]):
            raise ValueError("Recovery timing amendment differs from the completed episodes' active collector durations")
        reused = {"schema": "zombie-sim/gpu-reused-evidence-v3", "status": "VERIFIED",
                  "source_study": str(prior), "source_profile_status": profile_attempt["status"],
                  "source_study_sha256": file_digest(prior / "study.json"), "source_ledger_sha256": file_digest(prior / "ledger.json"),
                  "declaration_sha256": DECLARATION_SHA256, "source_pins": source_pins(), "environment": environment(old_settings.device),
                  "recovery_amendment_path": str(amendment_path), "recovery_amendment_sha256": file_digest(amendment_path),
                  "recovery_phase": recovery_attempt, "verification_phase": verification_attempt,
                  "original_incomplete_episode_preserved": str(original_incomplete),
                  "original_incomplete_preservation": {"data_files": len(partial_before), "ignored_suffixes": ["-shm"],
                      "basis": "all non-SHM files retain recovery-intent hashes, bytes, inode, mtime and ctime, plus exact inventory; interrupted data is not reused as a complete world"},
                  "utility_episodes": utility, "utility_exposure": original_probe["exposure"],
                  "serial_episodes": serial, "serial_case_ids": [case["instance_id"] for case in serial_cases],
                  "serial_cases_sha256": digest(serial_cases), "network_path": str(network_path),
                  "network_sha256": declaration["network_sha256"], "actor_proofs": actor_proofs,
                  "serial_final_history_proofs": [item["verified_final_history"] for item in serial_metadata],
                  "serial_timing": {"completed_episode_collector_wall_seconds": serial_seconds,
                      "sum_completed_collector_wall_seconds": sum(serial_seconds), "commit_file_mtime_unix": commit_times,
                      "completion_phase_names": ["profile", "serial-recovery-01"],
                      "basis": "sum of the two completed collector wall_seconds; runs are noncontiguous; excludes pause, failed prefix, worker/network startup and final commit hashing; their actual costs remain fully charged by carried ledgers"},
                  "files": list(files.values()), "trees": trees, "carried_usage": carried,
                  "scope_note": "Only train case content opened. Utility exposure retained across all four families; matched cost pair is open/scarce."}
        write_json(root / "reused-evidence.json", reused, exclusive=True)
        free = shutil.disk_usage(root).free
        settings = MARLConfig.from_dict(old_settings.to_dict())
        settings.min_free_bytes = max(limits["reserve_bytes"], free - (limits["bytes"] - carried["bytes"] - bytes_under(root)))
        recipe = {"scenario": cases[0]["scenario"], "splits": str(splits.path), "marl": settings.to_dict()}
        write_json(root / "recipe.json", recipe, exclusive=True)
        manifest = {**deepcopy(old_manifest), "schema": "zombie-sim/gpu-study-v3", "created_unix": started,
                    "driver_sha256": file_digest(__file__), "recipe_sha256": file_digest(root / "recipe.json"),
                    "split_manifest_path": str(splits.path), "carried_usage": carried, "initial_free_bytes": free,
                    "reused_evidence_sha256": file_digest(root / "reused-evidence.json"),
                    "measurement_scope": {"utility_worlds_reused": 4, "serial_neural_worlds_reused": 2,
                        "parallel_neural_worlds": 2, "evaluation_worlds_per_condition": 2,
                        "evaluation_conditions": list(CONDITIONS), "origin_partition": "train"}}
        manifest.pop("sha256", None)
        manifest["sha256"] = digest(manifest)
        guard()
        write_json(root / "study.json", manifest, exclusive=True)
        ledger["attempts"][0]["status"] = "PASS"
        emit({"status": "PREPARED", "study": str(root), "sha256": manifest["sha256"], "reused_evidence": reused["schema"]})
    except BaseException as error:
        ledger["attempts"][0].update(status="FAIL", error={"type": type(error).__name__, "message": str(error)})
        raise
    finally:
        ledger["attempts"][0].update(finished_unix=time.time(), seconds=time.time() - started, bytes_after=bytes_under(root))
        write_json(root / "ledger.json", ledger)


def exposure(episodes):
    roles, actions, events, successful = Counter(), Counter(), Counter(), Counter()
    contacts, completed_attacks, barrier_decisions = 0, 0, 0
    geometry_rejections, unverified_geometry_rejections = 0, 0
    obstacle_evidence = []
    rows = []
    for episode in episodes:
        metrics = episode.metrics
        declared_contacts = {}
        with sqlite3.connect(f"file:{episode.path}?mode=ro", uri=True) as connection:
            scenario_row = connection.execute("SELECT value FROM metadata WHERE key='scenario'").fetchone()
            scenario = json.loads(scenario_row[0]) if scenario_row else {}
            declared_barriers = scenario.get("barriers", [])
            if isinstance(declared_barriers, dict):
                declared_barriers = list(declared_barriers.values())
            for at, agent, data in connection.execute("SELECT time,agent,data FROM policy_decisions ORDER BY id"):
                item = json.loads(data)
                obs = item["observation"]
                self_state = obs["self_state"]
                species = self_state["type"]
                roles[f"{species}:{self_state.get('role') or 'NONE'}"] += 1
                action = item["intent"]["action"]
                actions[f"{species}:{action}"] += 1
                contacts += action in {"melee", "power_strike", "claw", "bite", "spit"}
                if metrics.get("metadata", {}).get("family") == "barriers" and action in {"move", "dash"}:
                    # Geometry evidence comes from the actual submitted path,
                    # not the visibility of an obstacle or a candidate menu.
                    path = item["intent"].get("parameters", {}).get("path", [])
                    from zombie_sim.geometry import blocking, contains, segment_intersects
                    hits = [str(barrier.get("id")) for barrier in declared_barriers if blocking(barrier)
                            and (any(contains(barrier, point) for point in path)
                                 or any(segment_intersects(a, b, barrier) for a, b in zip(path, path[1:])))]
                    if hits:
                        declared_contacts[(float(at), str(agent), action)] = sorted(hits)
        with sqlite3.connect(f"file:{episode.history_path}?mode=ro", uri=True) as connection:
            events.update(dict(connection.execute("SELECT kind,COUNT(*) FROM events GROUP BY kind")))
            for (payload,) in connection.execute("SELECT payload FROM events WHERE kind='action_completed'"):
                event = json.loads(zlib.decompress(payload))
                if event.get("outcome") == "SUCCEEDED":
                    successful[event.get("action", "unknown")] += 1
                if event.get("action") in {"melee", "power_strike", "claw", "bite", "spit"} and event.get("outcome") in {"SUCCEEDED", "MISSED"}:
                    completed_attacks += 1
            count = connection.execute("SELECT COUNT(*) FROM events WHERE kind='movement_blocked'").fetchone()[0]
            if metrics.get("metadata", {}).get("family") == "barriers":
                barrier_decisions += count
                for (payload,) in connection.execute("SELECT payload FROM events WHERE kind='intent_rejected'"):
                    event = json.loads(zlib.decompress(payload))
                    if (event.get("action") not in {"move", "dash"} or event.get("reason") != "PRECONDITION_FAILED"
                            or event.get("audit_reason") not in {"Movement point is blocked", "A path segment crosses blocking geometry"}):
                        continue
                    # The engine's exact messages originate in barrier-only
                    # predicates. Additionally require a path/declared-barrier
                    # intersection, matched to the submitted controller action.
                    key = (number(event["time"]), str(event["actor"]), event["action"])
                    hits = declared_contacts.get(key)
                    if not hits:
                        unverified_geometry_rejections += 1
                        continue
                    geometry_rejections += 1
                    if len(obstacle_evidence) < 64:
                        obstacle_evidence.append({"history": episode.history_path, "event_id": event.get("id"),
                                                  "intent_id": event.get("intent_id"), "actor": str(event["actor"]),
                                                  "time": event["time"], "action": event["action"],
                                                  "audit_reason": event["audit_reason"], "declared_barriers": hits})
        rows.append({"history": episode.history_path, "rollout": episode.path,
                     "family": metrics.get("metadata", {}).get("family"), "horizon": metrics["horizon"],
                     "simulated_seconds": metrics["simulated_seconds"]})
    checks = {"all_declared_roles": REQUIRED_ROLES <= set(roles), "attacks": completed_attacks > 0,
              "infection": events["infection"] > 0, "conversion": events["conversion"] > 0,
              "resource_effects": sum(successful[a] for a in ("pickup", "transfer", "eat", "scavenge", "first_aid", "treat_infection")) > 0,
              "obstacle_constrained_movement": barrier_decisions + geometry_rejections > 0}
    return {"status": "PASS" if all(checks.values()) else "INSUFFICIENT_EXPOSURE", "checks": checks,
            "roles": dict(roles), "attempted_actions": dict(actions), "completed_successful_actions": dict(successful),
            "events": dict(events), "attempted_attacks": contacts, "completed_attacks": completed_attacks,
            "barrier_family_movement_blocked": barrier_decisions,
            "barrier_family_declared_geometry_rejections": geometry_rejections,
            "barrier_family_unverified_geometry_rejections": unverified_geometry_rejections,
            "barrier_family_constraint_events": barrier_decisions + geometry_rejections,
            "obstacle_evidence": obstacle_evidence, "episodes": rows}


def _collect_tasks(tasks, workers):
    from zombie_sim.marl.collector import collect_worker
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        return list(pool.map(collect_worker, tasks))


def _tasks(study, directory, workers, network_path=None, cases=None):
    settings = study.settings.to_dict()
    settings["env_workers"] = workers
    result = []
    for index, case in enumerate(study.probe_cases() if cases is None else cases):
        task = {"scenario": case["scenario"], "output_dir": str(directory / f"episode-{index:02d}-{case['family']}"),
                "seed": case["scenario"]["seed"], "settings": settings, "policy_version": 0,
                "training_species": "both" if network_path else None,
                "metadata": {"family": case["family"], "stage": case["stage"], "split": "train",
                             "instance_id": case["instance_id"], "purpose": "profiling",
                             "behavior_directory": str(study.root / "profile-behavior")}}
        if network_path:
            task["network_path"] = str(network_path)
        else:
            task["actors"] = {}
        result.append(task)
    return result


def probe(study):
    study.verify_reuse()
    directory = study.root / "probe"
    directory.mkdir(exist_ok=False)
    report = {"status": "PASS", "policy": "utility reference; CPU rules", "measurement": "REUSED_VERIFIED",
              "wall_seconds": None, "new_worlds": 0, "reused_worlds": 4,
              "reused_evidence_sha256": study.manifest["reused_evidence_sha256"],
              "episodes": study.reused["utility_episodes"], "exposure": study.reused["utility_exposure"],
              "cost_accounting": "original full phase time/storage already charged in carried_usage; this verification phase is additionally charged"}
    write_json(directory / "report.json", report, exclusive=True)
    emit({"phase": "probe", "status": report["exposure"]["status"], "measurement": "REUSED_VERIFIED", "worlds": 4})


def _networks(seed, device):
    import torch
    from zombie_sim.marl.networks import RecurrentActor, CentralizedCritic
    from zombie_sim.marl.execution import configure_execution, prepare_network
    configure_execution(device, 1)
    torch.manual_seed(stable_seed(seed, "network"))
    actors = {s: prepare_network(RecurrentActor(s, 128), device) for s in ("Human", "Zombie")}
    critics = {s: prepare_network(CentralizedCritic(s, 128), device) for s in ("Human", "Zombie")}
    return actors, critics


def profile(study):
    import torch
    study.verify_reuse()
    probe_report = read_json(study.root / "probe/report.json")
    if probe_report["reused_evidence_sha256"] != study.manifest["reused_evidence_sha256"] or probe_report["exposure"]["status"] != "PASS":
        raise ValueError("Verify the four-family utility exposure before matched profiling")
    directory = study.root / "profile"
    directory.mkdir(exist_ok=False)
    network_path = directory / "frozen_networks.pt"
    shutil.copyfile(study.reused["network_path"], network_path)
    if file_digest(network_path) != study.reused["network_sha256"]:
        raise ValueError("Copied frozen profile networks differ from the reused serial networks")
    cases = study.compact_cases()
    serial_episodes = [EpisodeRollout.from_record(record) for record in study.reused["serial_episodes"]]

    def collection_row(episodes, workers, *, outer_seconds=None):
        row = {"workers": workers, "wall_seconds": outer_seconds,
               "episodes": [e.to_record() for e in episodes],
               "retained_bytes": sum(bytes_under(Path(e.path).parent) for e in episodes),
               "measurement": "REUSED_VERIFIED" if workers == 1 else "NEW_COLLECTION"}
        row["execution"] = execution_summary([e.metrics for e in episodes], require_neural=True)
        if workers > 1 and not row["execution"]["overlapping_worker_pairs"]:
            raise RuntimeError("Parallel profile lacks overlapping world-worker execution")
        times = [episode.metrics["execution"] for episode in episodes]
        row["worker_active_seconds_sum"] = sum(item["finished_unix"] - item["started_unix"] for item in times)
        row["collector_wall_sum_seconds"] = sum(episode.metrics["wall_seconds"] for episode in episodes)
        if workers == 1:
            row["timing_provenance"] = study.reused["serial_timing"]
            row["timing_basis"] = "sum of completed collector durations only; original open and recovered scarce runs are noncontiguous; no elapsed timestamp span is used"
        else:
            # Outer stopwatch includes spawned process initialization, network
            # reconstruction, whole worlds, checkpoints, hashes and pool exit.
            row["worker_span_seconds"] = max(item["finished_unix"] for item in times) - min(item["started_unix"] for item in times)
            row["outer_minus_worker_span_seconds"] = max(0., outer_seconds - row["worker_span_seconds"])
            row["timing_basis"] = "new complete-pair outer stopwatch, including worker/network startup, collection, final checkpoints, commit hashing and pool exit"
        row["decision_counts"] = []
        for episode in episodes:
            with sqlite3.connect(f"file:{episode.path}?mode=ro&immutable=1", uri=True) as connection:
                row["decision_counts"].append(dict(connection.execute("SELECT species,COUNT(*) FROM decisions GROUP BY species")))
        return row

    rows = [collection_row(serial_episodes, 1)]
    write_json(directory / "collection.json", {"status": "RUNNING", "case_ids": study.reused["serial_case_ids"], "profiles": rows})
    study.guard()
    started = time.monotonic()
    episodes = _collect_tasks(_tasks(study, directory / "workers-2", 2, network_path, cases=cases), 2)
    rows.append(collection_row(episodes, 2, outer_seconds=time.monotonic() - started))
    if [episode.metrics["metadata"]["instance_id"] for episode in episodes] != study.reused["serial_case_ids"]:
        raise ValueError("Parallel profile changed the declared case ordering")
    write_json(directory / "collection.json", {"status": "RUNNING", "case_ids": study.reused["serial_case_ids"], "profiles": rows})
    # Compare actual biological outcomes/actions; timestamps and process receipts differ.
    matched = all({k: a["metrics"].get(k) for k in OUTCOME_KEYS} == {k: b["metrics"].get(k) for k in OUTCOME_KEYS}
                  for a, b in zip(rows[0]["episodes"], rows[1]["episodes"]))
    if not matched:
        raise RuntimeError("Matched one/two-worker profile changed world outcomes")
    actors, critics = _networks(study.settings.seed, study.settings.device)
    payload = torch.load(network_path, map_location="cpu", weights_only=True)
    for species in ("Human", "Zombie"):
        actors[species].load_state_dict(payload["actors"][species])
        critics[species].load_state_dict(payload["critics"][species])
    optimizers = {s + "_actor": torch.optim.Adam(actors[s].parameters(), lr=study.settings.learning_rate) for s in actors}
    optimizers.update({s + "_critic": torch.optim.Adam(critics[s].parameters(), lr=study.settings.learning_rate) for s in critics})
    from zombie_sim.marl.optimization import recurrent_ppo_update
    from zombie_sim.marl.execution import ExecutionProbe
    optimizer_profiles = {}
    for species in ("Human", "Zombie"):
        study.guard()
        started = time.monotonic()
        before = {"actor": tensor_digest(actors[species]), "critic": tensor_digest(critics[species])}
        with ExecutionProbe(study.settings.device, directory / "optimizer" / species.lower(), "optimization") as observed:
            observed.register("actor/" + species, actors[species])
            observed.register("critic/" + species, critics[species])
            diagnostics = recurrent_ppo_update(actors, critics, optimizers, episodes, study.settings, species,
                                               random.Random(stable_seed(study.settings.seed, "minibatch", species)),
                                               policy_version="0", execution=observed)
        diagnostics["execution"] = observed.result
        diagnostics["parameters_changed"] = {"actor": before["actor"] != tensor_digest(actors[species]),
                                             "critic": before["critic"] != tensor_digest(critics[species])}
        if not all(diagnostics["parameters_changed"].values()):
            raise RuntimeError("Profile optimizer did not update both actor and critic")
        if (observed.result["cuda_kernel_events"] <= 0 or not observed.result["gradients"]
                or set(observed.result["gradients"].values()) != {"cuda:0"}):
            raise RuntimeError("Both species optimizer profiles require actual CUDA gradient/kernel evidence")
        torch.cuda.synchronize()
        optimizer_profiles[species] = {"seconds": time.monotonic() - started, "diagnostics": diagnostics,
                                       "learning_decisions": sum(row[species] for row in rows[-1]["decision_counts"])}
        write_json(directory / "optimizer-progress.json", optimizer_profiles)
        emit({"phase": "profile-optimizer", "species": species, "seconds": optimizer_profiles[species]["seconds"]})
    # The optimizer updates return/index data, so preserve the new shard commit pins.
    rows[-1]["episodes"] = [e.to_record() for e in episodes]
    rows[-1]["retained_bytes_after_optimizer"] = bytes_under(directory / "workers-2")
    report = {"status": "PASS", "matched_outcomes": matched, "profiles": rows,
              "case_ids": study.reused["serial_case_ids"], "origin_partition": "train",
              "reused_evidence_sha256": study.manifest["reused_evidence_sha256"],
              "optimizer_seconds": sum(row["seconds"] for row in optimizer_profiles.values()),
              "optimizer_profiles": optimizer_profiles,
              "exposure": study.reused["utility_exposure"], "exposure_basis": "four verified complete original utility worlds; no inferred exposure from candidate presence",
              "network_sha256": file_digest(network_path),
              "serial_completed_collector_seconds": rows[0]["collector_wall_sum_seconds"],
              "parallel_complete_outer_seconds": rows[1]["wall_seconds"],
              "conservative_serial_to_parallel_cost_ratio": rows[0]["collector_wall_sum_seconds"] / rows[1]["wall_seconds"],
              "timing_comparison_caveat": "differing timing inclusion: serial sums completed collector durations and excludes initial worker/network startup plus final commit hashing; parallel outer time includes these. This conservative comparison is not a matched end-to-end speedup measurement. Paused time and failed prefixes are excluded from timing comparison but all actual failed/recovery costs are charged in the ledger. Admission uses only new parallel outer time."}
    write_json(directory / "report.json", report, exclusive=True)
    emit({"phase": "profile", "status": "PASS", "optimizer_seconds": report["optimizer_seconds"],
          "exposure": report["exposure"]["status"], "conservative_serial_to_parallel_cost_ratio": report["conservative_serial_to_parallel_cost_ratio"]})


def evaluation_cost(study):
    """Actual actor-only costs on the same fixed pair of TRAINING worlds."""
    import torch
    from zombie_sim.marl.evaluation import evaluate, verify_report
    from zombie_sim.marl.model import MARLModel
    from zombie_sim.marl.networks import RecurrentActor
    study.verify_reuse()
    profile_report = read_json(study.root / "profile/report.json")
    if profile_report["status"] != "PASS" or profile_report["case_ids"] != study.reused["serial_case_ids"]:
        raise ValueError("Finish the declared matched profile before evaluation-cost measurement")
    directory = study.root / "evaluation-cost"
    directory.mkdir(exist_ok=False)
    network_path = study.root / "profile/frozen_networks.pt"
    if file_digest(network_path) != study.reused["network_sha256"]:
        raise ValueError("Evaluation-cost actors must use the unchanged frozen profile tensors")
    payload = torch.load(network_path, map_location="cpu", weights_only=True)
    training_cases = study.compact_cases()
    cases = [{**deepcopy(case), "split": "development", "origin_partition": "train"} for case in training_cases]
    plan = {"schema": "zombie-sim/gpu-evaluation-cost-plan-v2", "origin_partition": "train", "split": "development",
            "study_sha256": study.manifest["sha256"], "profile_sha256": file_digest(study.root / "profile/report.json"),
            "reused_evidence_sha256": study.manifest["reused_evidence_sha256"], "network_sha256": file_digest(network_path),
            "case_ids": study.reused["serial_case_ids"], "training_cases_sha256": digest(training_cases),
            "conditions": list(CONDITIONS), "worlds_per_condition": 2, "total_worlds": 8,
            "agents": 32, "horizon": 600, "settings": study.settings.to_dict(),
            "interpretation": "training-case pipeline cost only; no validation, held-out, or trained-policy effectiveness evidence"}
    write_json(directory / "plan.json", plan, exclusive=True)
    artifacts = {}
    for species in ("Human", "Zombie"):
        actor = RecurrentActor(species, study.settings.hidden_size)
        actor.load_state_dict(payload["actors"][species])
        destination = directory / "actors" / species.lower()
        MARLModel({"candidate_limit": study.settings.candidate_limit}, species=species, actor=actor).save(
            destination, training_status="untrained", metadata={"purpose": "frozen-profile inference cost",
                                                               "profile_network_sha256": plan["network_sha256"]})
        loaded = MARLModel.load(destination)
        if any(not torch.equal(value.detach().cpu(), payload["actors"][species][key])
               for key, value in loaded.actor.state_dict().items()):
            raise ValueError("Portable evaluation actor differs from the declared profile weights")
        artifacts[species] = str(destination)
    mapping = {"utility-reference": (), "human-vs-utility": ("Human",),
               "zombie-vs-utility": ("Zombie",), "learned-pair": ("Human", "Zombie")}
    report = {"schema": "zombie-sim/gpu-evaluation-cost-v2", "status": "RUNNING", "conditions": [],
              "plan_sha256": file_digest(directory / "plan.json"), "case_ids": plan["case_ids"],
              "profile_sha256": plan["profile_sha256"], "origin_partition": "train", "split": "development"}
    write_json(directory / "report.json", report, exclusive=True)
    for condition in CONDITIONS:
        study.guard()
        policies = {species: {"artifact": artifacts[species]} for species in mapping[condition]}
        destination = directory / condition
        before_bytes, started = bytes_under(study.root), time.monotonic()
        evaluated = evaluate(cases, policies, destination, settings=study.settings, split="development", opponent=condition)
        outer_seconds = time.monotonic() - started
        verify_report(evaluated)
        if [row["scenario_id"] for row in evaluated["rows"]] != plan["case_ids"]:
            raise ValueError("Evaluation-cost case coverage differs from the frozen training pair")
        metrics = [row["metrics"] for row in evaluated["rows"]]
        if any(row["n0"] != 32 or row["horizon"] != 600 or row["simulated_seconds"] != 600 for row in metrics):
            raise ValueError("Cost profiling requires complete declared 600-second worlds")
        observed = execution_summary(metrics, require_neural=condition != "utility-reference")
        if not observed["overlapping_worker_pairs"] or len(observed["pids"]) != 2:
            raise RuntimeError("Evaluation-cost measurement lacks actual two-worker overlap")
        expected_roles = {"opponent/" + species for species in mapping[condition]}
        if any(set(row["execution"]["actual_devices"]) != expected_roles for row in metrics):
            raise ValueError("Inference-only cost contains unexpected neural roles or critics")
        episode_bytes = [bytes_under(Path(row["rollout_path"]).parent) for row in evaluated["rows"]]
        policy_decision_counts = []
        for item in evaluated["rows"]:
            with sqlite3.connect(f"file:{item['rollout_path']}?mode=ro&immutable=1", uri=True) as connection:
                counts = dict(connection.execute("SELECT c.species,COUNT(*) FROM policy_decisions p JOIN controllers c ON p.controller=c.key GROUP BY c.species"))
                total = connection.execute("SELECT COUNT(*) FROM policy_decisions").fetchone()[0]
                if sum(counts.values()) != total:
                    raise ValueError("A policy decision has no species/controller provenance")
                policy_decision_counts.append({"case_id": item["scenario_id"], "counts": counts})
        retained = bytes_under(destination)
        global_delta = max(retained, bytes_under(study.root) - before_bytes)
        # Include catalog/shared artifacts outside this condition directory.
        outside_episodes = max(0, global_delta - sum(episode_bytes))
        maximum_world = max(row["wall_seconds"] for row in metrics)
        overhead = max(0., outer_seconds - maximum_world)
        row = {"condition": condition, "status": "PASS", "workers": 2, "worlds": 2,
               "wall_seconds": outer_seconds, "evaluation_report_wall_seconds": evaluated["wall_seconds"],
               "maximum_collector_world_seconds": maximum_world, "outer_overhead_seconds_per_wave": overhead,
               "retained_bytes": retained, "study_bytes_delta": global_delta, "episode_bytes": episode_bytes,
               "non_episode_bytes": outside_episodes, "execution": observed,
               "policy_decision_counts": policy_decision_counts,
               "report": str(destination / "report.json"), "report_sha256": file_digest(destination / "report.json"),
               "measurement": "complete two-world outer stopwatch, including policy load, spawn, model reconstruction, history analysis, checkpoints and report writes"}
        report["conditions"].append(row)
        write_json(directory / "report.json", report)
        emit({"phase": "evaluation-cost", "condition": condition, "wall_seconds": outer_seconds,
              "retained_bytes": global_delta, "worlds": 2})
    report.update(status="PASS", retained_bytes=bytes_under(directory))
    write_json(directory / "report.json", report)


def admit(study):
    report = read_json(study.root / "profile/report.json")
    if report["status"] != "PASS" or report["exposure"]["status"] != "PASS":
        raise ValueError("Training requires successful profiling and non-trivial exposure; retain candidate and revise distribution")
    parallel = next(row for row in report["profiles"] if row["workers"] == 2)
    episode_metrics = [row["metrics"] for row in parallel["episodes"]]
    costs = read_json(study.root / "evaluation-cost/report.json")
    if (costs["status"] != "PASS" or costs["profile_sha256"] != file_digest(study.root / "profile/report.json")
            or costs["case_ids"] != study.reused["serial_case_ids"]
            or [row["condition"] for row in costs["conditions"]] != list(CONDITIONS)):
        raise ValueError("Admission requires all four measured inference-only conditions on the fixed training pair")
    if len(episode_metrics) != 2 or len(parallel["decision_counts"]) != 2:
        raise ValueError("Compact neural profile must contain exactly the two declared worlds")
    applicable = {"Human": {"human-vs-utility", "learned-pair"}, "Zombie": {"zombie-vs-utility", "learned-pair"}}
    count_evidence = {species: [{"condition": "both-species-training-profile", "count": row.get(species, 0)}
                                for row in parallel["decision_counts"]] for species in applicable}
    for condition in costs["conditions"]:
        if len(condition["policy_decision_counts"]) != 2:
            raise ValueError("Opponent-mix projection lacks complete per-species policy counts")
        for species in applicable:
            if condition["condition"] in applicable[species]:
                count_evidence[species].extend({"condition": condition["condition"], "case_id": row["case_id"],
                                               "count": row["counts"].get(species, 0)} for row in condition["policy_decision_counts"])
    minima = {species: min(row["count"] for row in evidence) for species, evidence in count_evidence.items()}
    maxima = {species: max(row["count"] for row in evidence) for species, evidence in count_evidence.items()}
    if min(minima.values()) <= 0:
        raise ValueError("Cannot admit training when an observed applicable opponent condition has zero focal decisions")
    worlds_per_update = {species: 2 * math.ceil(math.ceil(study.settings.rollout / count) / 2) for species, count in minima.items()}
    # New parallel outer timing includes worker/network startup, persistence,
    # commit hashing and pool exit. Charge its full overhead for every wave.
    neural_world_seconds = max(m["wall_seconds"] for m in episode_metrics)
    startup_per_wave = max(0., parallel["wall_seconds"] - neural_world_seconds)
    seconds_per_world = max(neural_world_seconds, *(row["maximum_collector_world_seconds"] for row in costs["conditions"]))
    bytes_per_world = max(*(bytes_under(Path(row["path"]).parent) for row in parallel["episodes"]),
                          *(size for row in costs["conditions"] for size in row["episode_bytes"]))
    training_seconds = 0.
    training_basis = {}
    for species in ("Human", "Zombie"):
        timing = report["optimizer_profiles"][species]
        rate = timing["seconds"] / max(1, timing["learning_decisions"])
        decisions = worlds_per_update[species] * maxima[species]
        species_seconds = 4 * (worlds_per_update[species] / 2 * (seconds_per_world + startup_per_wave) + decisions * rate)
        training_seconds += species_seconds
        training_basis[species] = {"updates": 4, "minimum_learning_decisions_per_world": minima[species],
                                  "worlds_per_update": worlds_per_update[species], "optimizer_seconds_per_decision": rate,
                                  "projected_decisions_per_update": decisions, "raw_seconds": species_seconds}
    evaluation_projection = []
    from zombie_sim.marl.evaluation import verify_report
    for row in costs["conditions"]:
        path = Path(row["report"])
        if file_digest(path) != row["report_sha256"] or row["worlds"] != 2 or row["workers"] != 2:
            raise ValueError("A measured inference-only cost report changed")
        evaluated = verify_report(read_json(path))
        if len(evaluated["rows"]) != 2 or evaluated["split"] != "development":
            raise ValueError("Evaluation-cost evidence has the wrong scope")
        worlds = study.manifest["scope"]["validation"] + study.manifest["scope"]["test"]
        if worlds != 32:
            raise ValueError("Every final condition still requires 16 validation plus 16 held-out worlds")
        waves = math.ceil(worlds / 2)
        # Raw worst retained world replicated for each slot, plus actual pair
        # overhead. No archive/compression assumption enters this projection.
        wave_bytes = 2 * max(row["episode_bytes"]) + row["non_episode_bytes"]
        evaluation_projection.append({"condition": row["condition"], "validation_worlds": 16, "test_worlds": 16,
                                      "total_worlds": worlds, "workers": 2, "waves": waves,
                                      "measured_pair_seconds": row["wall_seconds"], "measured_pair_bytes": row["study_bytes_delta"],
                                      "projected_wave_bytes": wave_bytes, "raw_seconds": waves * row["wall_seconds"],
                                      "raw_bytes": waves * wave_bytes})
    checkpoint_bytes, checkpoint_seconds = 8 * 256 * 1024 ** 2, 8 * 60
    training_bytes = 4 * sum(worlds_per_update.values()) * bytes_per_world
    projected_seconds = 1.5 * (training_seconds + sum(row["raw_seconds"] for row in evaluation_projection)) + checkpoint_seconds
    projected_bytes = math.ceil(1.5 * (training_bytes + sum(row["raw_bytes"] for row in evaluation_projection)) + checkpoint_bytes)
    receipt = {"schema": "zombie-sim/gpu-study-admission-v2", "status": "REFUSED", "created_unix": time.time(),
               "profile_sha256": file_digest(study.root / "profile/report.json"), "study_sha256": study.manifest["sha256"],
               "evaluation_cost_sha256": file_digest(study.root / "evaluation-cost/report.json"),
               "projected_remaining_seconds": projected_seconds, "projected_remaining_bytes": projected_bytes,
               "projected_worlds_per_update": worlds_per_update, "safety_factor": 1.5, "startup_seconds_per_wave": startup_per_wave,
               "training_basis": training_basis, "training_raw_bytes": training_bytes, "training_bytes_per_world": bytes_per_world,
               "training_count_evidence": count_evidence,
               "evaluation_projection": evaluation_projection, "total_final_evaluation_worlds": 128,
               "checkpoint_reserve": {"bytes": checkpoint_bytes, "seconds": checkpoint_seconds,
                                      "basis": "explicit unmeasured reserve: 256 MiB and 60 seconds for each of eight checkpoints"},
               "basis": "two complete parallel training worlds; both measured PPO rates; actual per-condition inference-only costs for 16 validation +16 test worlds each; raw retained storage; 1.5 safety factor; checkpoint reserve",
               "limitations": "two fixed training layouts and initial frozen policies; minima include neural focal policy against utility and learned opponents, but future league snapshots/policies and other layouts remain unmeasured; estimates do not prove final-policy costs; hard guards remain active throughout",
               "current_usage": study.resource_state()}
    try:
        study.guard(projected_seconds, projected_bytes)
    except StudyBudgetExceeded as error:
        receipt["reason"] = str(error)
        write_json(study.root / "admission.json", receipt, exclusive=True)
        raise
    receipt["status"] = "ADMITTED"
    write_json(study.root / "admission.json", receipt, exclusive=True)
    emit(receipt)


def require_admission(study):
    receipt = read_json(study.root / "admission.json")
    if receipt["status"] != "ADMITTED" or receipt["study_sha256"] != study.manifest["sha256"]:
        raise ValueError("No accepted resource/exposure admission for this study")
    if receipt["profile_sha256"] != file_digest(study.root / "profile/report.json"):
        raise ValueError("Admission profile changed")
    if receipt["evaluation_cost_sha256"] != file_digest(study.root / "evaluation-cost/report.json"):
        raise ValueError("Admission inference-only measurements changed")
    study.guard()


def train(study):
    require_admission(study)
    from zombie_sim.marl.trainer import train as train_models
    directory = study.root / "training"
    metrics_path = directory / "metrics.json"
    result = read_json(metrics_path) if metrics_path.exists() else {"updates": 0, "actual_decisions": 0}
    options = study.settings_for_training()
    while result["updates"] < study.manifest["updates"]:
        study.guard()
        previous_update = result["updates"]
        options["decisions"] = result["actual_decisions"] + study.settings.rollout
        reference = directory / "latest_checkpoint.json"
        result = train_models(study.recipe["scenario"], directory, options,
                              resume=reference if reference.exists() else None)
        if result["updates"] != previous_update + 1:
            raise RuntimeError("One-update study progression was violated")
        observed = result["updates_log"][-1]["execution"]
        if observed["cuda_kernel_events"] <= 0 or not observed["gradients"] or set(observed["gradients"].values()) != {study.settings.device}:
            raise RuntimeError("Training update lacks CUDA gradient/optimizer evidence")
        emit({"phase": "train", "update": result["updates"], "actual_decisions": result["actual_decisions"],
              "decisions_by_species": result["decisions_by_species"], "checkpoint": result["checkpoint"]})
    counts = Counter(row["species"] for row in result["updates_log"])
    if counts != Counter({"Human": 4, "Zombie": 4}):
        raise RuntimeError("The final study must contain four completed updates per species")
    if any(row.get("actor_steps", 0) < 1 or row.get("critic_steps", 0) < 1 for row in result["updates_log"]):
        raise RuntimeError("A completed update did not change both actor and critic")
    write_json(study.root / "trained.json", {"status": "PASS", "artifacts": result["artifacts"],
               "checkpoint": result["checkpoint"], "metrics_sha256": file_digest(metrics_path),
               "updates_by_species": dict(counts), "decisions_by_species": result["decisions_by_species"]}, exclusive=True)


def condition_policies(study, condition):
    trained = read_json(study.root / "trained.json")
    if trained["status"] != "PASS":
        raise ValueError("No complete trained model pair")
    chosen = {"utility-reference": (), "human-vs-utility": ("Human",), "zombie-vs-utility": ("Zombie",),
              "learned-pair": ("Human", "Zombie")}[condition]
    return {species: {"artifact": trained["artifacts"][species]} for species in chosen}


def evaluate_partition(study, partition):
    require_admission(study)
    from zombie_sim.marl.evaluation import evaluate, verify_report
    outputs = []
    for condition in CONDITIONS:
        study.guard()
        selection = study.root / "selections" / (condition + ".json") if partition == "test" else None
        cases = study.splits.load(partition, selection, purpose="evaluation")
        output = study.root / partition / condition
        if (output / "report.json").exists():
            # Retain unsuccessful units; no repeated sealed trials until one wins.
            report = verify_report(read_json(output / "report.json"))
        else:
            report = evaluate(cases, condition_policies(study, condition), output, settings=study.settings,
                              split=partition, selection=selection, opponent=condition)
            verify_report(report)
        observed = execution_summary([row["metrics"] for row in report["rows"]], require_neural=condition != "utility-reference")
        if not observed["overlapping_worker_pairs"]:
            raise RuntimeError("Evaluation lacks overlapping world-worker execution")
        outputs.append({"condition": condition, "report": str(output / "report.json"), "sha256": file_digest(output / "report.json")})
        emit({"phase": partition, "condition": condition, "status": report["status"], "worlds": len(report["rows"]),
              "wall_seconds": report["wall_seconds"]})
    write_json(study.root / (partition + ".json"), {"status": "PASS", "conditions": outputs}, exclusive=True)


def freeze(study):
    from zombie_sim.marl.tuning import freeze_selection
    report = read_json(study.root / "validation.json")
    if report["status"] != "PASS":
        raise ValueError("Validation conditions are incomplete")
    for condition in CONDITIONS:
        policies = condition_policies(study, condition)
        validation_path = study.root / "validation" / condition / "report.json"
        expected = next(row["sha256"] for row in report["conditions"] if row["condition"] == condition)
        if file_digest(validation_path) != expected:
            raise ValueError("Validation evidence changed")
        freeze_selection(study.root / "selections" / (condition + ".json"),
                         artifacts={s: p["artifact"] for s, p in policies.items()},
                         split_manifest=study.splits.path, settings=study.settings,
                         validation=[read_json(validation_path)], baselines=["utility-reference"],
                         policies=policies, opponent=condition)
    emit({"phase": "freeze", "status": "PASS", "conditions": list(CONDITIONS)})


def install(study):
    from zombie_sim.marl.registration import install_artifact
    if read_json(study.root / "test.json")["status"] != "PASS":
        raise ValueError("Finish the declared held-out procedure before installing this study pair")
    actors = read_json(study.root / "trained.json")["artifacts"]
    result = {s: install_artifact(path, label=f"GPU pipeline study · {s}") for s, path in actors.items()}
    write_json(study.root / "installed.json", result, exclusive=True)
    emit({"phase": "install", "installed": result})


def summarize(study):
    from zombie_sim.marl.evaluation import aggregate, verify_report
    result = {"schema": "zombie-sim/gpu-study-summary-v1", "status": "INCOMPLETE", "study_sha256": study.manifest["sha256"],
              "scope": study.manifest["scope"], "usage": study.resource_state(), "conditions": {},
              "interpretation": "One training seed; descriptive pipeline results, no calibrated superiority or emergence claim"}
    for partition in ("validation", "test"):
        result["conditions"][partition] = {}
        for condition in CONDITIONS:
            path = study.root / partition / condition / "report.json"
            if path.exists():
                report = verify_report(read_json(path))
                result["conditions"][partition][condition] = {"status": report["status"], "worlds": len(report["rows"]),
                    "Human": aggregate(report, "Human"), "Zombie": aggregate(report, "Zombie"), "report_sha256": file_digest(path)}
    if all(len(result["conditions"][p]) == len(CONDITIONS) for p in ("validation", "test")) and (study.root / "trained.json").exists():
        result["status"] = "PASS"
        result["trained"] = read_json(study.root / "trained.json")
    write_json(study.root / "summary.json", result)
    emit(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "probe", "profile", "evaluation-cost", "admit", "train", "validate", "freeze", "test", "install", "summarize"))
    parser.add_argument("--study", required=True)
    parser.add_argument("--resume", action="store_true", help="Continue training or already completed evaluation conditions; never discard a failure")
    parser.add_argument("--carry-from", help="For a replacement candidate: charge the prior candidate and all its inherited costs")
    parser.add_argument("--reuse-driver", help="Prepare only: archived original ce7cad driver source; defaults to scripts/task3_gpu_study.py")
    parser.add_argument("--recovery-amendment", help="Prepare only: immutable serial-recovery-01 amendment; defaults to the carried candidate's receipt")
    args = parser.parse_args()
    if args.phase == "prepare":
        if args.resume:
            raise ValueError("Preparation is immutable and cannot resume")
        prepare(args.study, args.carry_from, args.reuse_driver or "scripts/task3_gpu_study.py", args.recovery_amendment)
        return
    if args.carry_from or args.reuse_driver or args.recovery_amendment:
        raise ValueError("--carry-from, --reuse-driver and --recovery-amendment apply only when preparing a new candidate")
    study = Study(args.study)
    functions = {"probe": probe, "profile": profile, "evaluation-cost": evaluation_cost, "admit": admit, "train": train,
                 "validate": lambda s: evaluate_partition(s, "validation"), "freeze": freeze,
                 "test": lambda s: evaluate_partition(s, "test"), "install": install, "summarize": summarize}
    if args.phase == "summarize":
        summarize(study)
        return
    if args.resume and args.phase not in ("train", "validate", "test"):
        raise ValueError("This phase has immutable outputs and does not support retry")
    with study.phase(args.phase, resume=args.resume):
        functions[args.phase](study)


if __name__ == "__main__":
    main()
