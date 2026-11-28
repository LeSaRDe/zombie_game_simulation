"""I32 managed-admission, initialization equivalence and cancellation checks.

Only disposable workspaces are mutated. The reported user configuration is read
from the retained review copy. Run with PYTHONPATH=src and a new --output path.
"""
from __future__ import annotations

import argparse
import asyncio
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from zombie_sim.application import RunManager, RunWorker, ViewCancelled
from zombie_sim.config import ConfigurationService, PlacementError
from zombie_sim.engine import Simulation
from zombie_sim.initialization import InitializationPreparationService, PreparationError
from zombie_sim.read_tasks import ReadPool
from zombie_sim.server import ConfigurationHTTPController, HTTPReadController
from zombie_sim.storage import History

ROOT = Path(__file__).resolve().parents[1]
SMALL = {"preset": "small", "population": {"humans": 12, "zombies": 3},
         "execution": {"workers": 1}, "horizon": 4}
LEGACY = {"population": {"humans": 4, "zombies": 4,
                         "human_roles": {"WARRIOR": 2, "DOCTOR": 2},
                         "zombie_roles": {"RUNNER": 2, "TYRANT": 2}},
          "role_assignment_order": "legacy_insertion_v1",
          "placement": {"minimum_separation": 0, "cross_type_separation": 0},
          "execution": {"workers": 1}, "horizon": 2}


def await_status(manager, run_id, statuses, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        row = manager._row(run_id)
        if row["status"] in statuses:
            return row
        time.sleep(.025)
    raise AssertionError(f"Run did not reach {statuses}: {manager._row(run_id)}")


class InitializationIntegrationChecks(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="zombie-i32-integration-")
        self.root = Path(self.temporary.name)
        self.manager = RunManager(self.root)
        self.readers = ReadPool(self.root)
        self.controller = ConfigurationHTTPController(self.manager.configuration, self.readers,
            preparations=self.manager.preparations, visualization=self.manager.visualization)

    def tearDown(self):
        self.readers.close()
        self.manager.close()
        self.temporary.cleanup()

    def prepare(self, config=SMALL):
        return self.manager.preparations.publish(InitializationPreparationService().prepare(config))

    def test_actual_failure_is_pre_admission_and_structured(self):
        config = json.loads((ROOT / "artifacts/issue32-review/user-config/ecf295485c124a2c8a17a5ac0a215118.json").read_text())["config"]
        original = deepcopy(config)
        checked = self.controller.validate(config)
        self.assertEqual(checked["initialization_status"], "unchecked")
        with self.assertRaises(PlacementError) as caught:
            self.controller.prepare({"config": config})
        error = caught.exception
        self.assertEqual(error.code, "PLACEMENT_EXACT_EXHAUSTED")
        self.assertEqual(error.path, "placement")
        self.assertEqual(error.details["attempts"], 10000)
        self.assertFalse(error.details["infeasibility_proven"])
        self.assertFalse(error.details["fallback_occurred"])
        self.assertEqual(config, original)
        self.assertEqual(self.manager.list_runs(), [])
        self.assertEqual(self.manager.catalog.lease_count(), 0)
        self.assertEqual(self.manager.preparations.status()["artifacts"], 0)

    def test_prepared_and_direct_execution_are_exactly_equal(self):
        for backend in ("memory", "sqlite"):
            prepared = self.prepare()
            with Simulation(SMALL, workers=1, backend=backend, run_id="comparison") as direct:
                with patch.object(ConfigurationService, "place", side_effect=AssertionError("Resampled prepared input")):
                    reused = Simulation(SMALL, workers=1, backend=backend, run_id="comparison", initializer=prepared)
                with reused:
                    self.assertEqual(direct.state, reused.state)
                    self.assertEqual(list(direct.state["agents"]), list(reused.state["agents"]))
                    self.assertEqual(direct.queue, reused.queue)
                    self.assertEqual(direct.history.runtime_at()["queue"], reused.history.runtime_at()["queue"])
                    self.assertIsNone(direct.history.get_metadata("initialization_preparation"))
                    self.assertEqual(reused.history.get_metadata("initialization_preparation")["artifact_id"], prepared.artifact_id)
                    direct.advance_until(2, return_snapshot=False)
                    reused.advance_until(2, return_snapshot=False)
                    self.assertEqual(direct.state, reused.state)
                    self.assertEqual(direct.history.events(), reused.history.events())
                    self.assertEqual(direct.random_draws, reused.random_draws)
                    self.assertEqual(direct.decisions, reused.decisions)

    def test_matching_preview_reuses_without_sampler(self):
        first = self.controller.prepare({"config": SMALL, "include_view": False})
        with patch.object(self.readers, "call", side_effect=AssertionError("Repeated preparation")):
            preview = self.controller.prepare({"config": first["resolved"], "artifact_id": first["artifact_id"], "include_view": True})
        self.assertEqual(preview["artifact_id"], first["artifact_id"])
        self.assertEqual(len(preview["view"]["state"]["agents"]), 15)
        self.assertEqual(self.manager.list_runs(), [])

    def test_invalid_seed_token_and_custom_provider_rejected_before_admission(self):
        prepared = self.prepare()
        changed = {**prepared.resolved, "seed": 987}
        with self.assertRaises(PreparationError):
            self.manager.create(changed, "changed", prepared_artifact_id=prepared.artifact_id)
        with self.assertRaises(PreparationError):
            self.manager.create(SMALL, "missing", prepared_artifact_id="0" * 32)
        class CustomConfiguration(ConfigurationService):
            pass
        old = self.manager.configuration
        self.manager.configuration = CustomConfiguration()
        try:
            with self.assertRaises(PreparationError):
                self.manager.create(SMALL, "custom", prepared_artifact_id=prepared.artifact_id)
        finally:
            self.manager.configuration = old
        self.assertEqual(self.manager.list_runs(), [])

    def test_legacy_role_order_survives_managed_admission_restart_and_retry(self):
        prepared = self.prepare(LEGACY)
        with Simulation(LEGACY, workers=1, run_id="legacy-direct") as direct:
            expected = deepcopy(direct.state)
        expected.pop("run_id")
        with patch.object(self.manager, "launch_worker"):
            receipt = self.manager.create(LEGACY, "legacy-create", prepared_artifact_id=prepared.artifact_id)
        stored = json.loads(self.manager.catalog.command("legacy-create")["request"])
        self.assertEqual(stored["config"]["legacy_role_order"]["human_roles"], ["WARRIOR", "DOCTOR"])
        self.assertEqual(stored["config"]["legacy_role_order"]["zombie_roles"], ["RUNNER", "TYRANT"])
        self.manager.preparations.discard(prepared.artifact_id)
        self.manager.close()
        self.manager = RunManager(self.root)
        self.assertEqual(self.manager.create(stored["config"], "legacy-create", prepared_artifact_id=prepared.artifact_id), receipt)
        await_status(self.manager, receipt["run_id"], {"paused"})
        self.assertEqual(self.manager.create(LEGACY, "legacy-create", prepared_artifact_id=prepared.artifact_id), receipt)
        with closing(History(self.root / "runs" / receipt["run_id"] / "run.sqlite", read_only=True)) as history:
            actual = history.state_at()
            actual.pop("run_id")
            self.assertEqual(actual, expected)
        opposite = deepcopy(LEGACY)
        opposite["population"]["human_roles"] = {"DOCTOR": 2, "WARRIOR": 2}
        with self.assertRaises(ValueError):
            self.manager.create(opposite, "legacy-create", prepared_artifact_id=prepared.artifact_id)
        self.assertEqual(len(self.manager.list_runs()), 1)

    def test_legacy_preparation_rejects_different_role_order_before_admission(self):
        prepared = self.prepare(LEGACY)
        opposite = deepcopy(LEGACY)
        opposite["population"]["zombie_roles"] = {"TYRANT": 2, "RUNNER": 2}
        with self.assertRaises(PreparationError):
            self.manager.create(opposite, "legacy-reversed", prepared_artifact_id=prepared.artifact_id)
        self.assertEqual(self.manager.list_runs(), [])
        self.assertEqual(self.manager.catalog.lease_count(), 0)

    def test_catalog_rollback_does_not_leave_attached_input(self):
        prepared = self.prepare()
        with patch.object(self.manager.catalog, "insert_command", side_effect=OSError("catalog write failed")):
            with self.assertRaises(OSError):
                self.manager.create(SMALL, "rollback", prepared_artifact_id=prepared.artifact_id)
        self.assertEqual(self.manager.list_runs(), [])
        self.assertEqual(list((self.root / "runs").glob("*/prepared-initialization.json")), [])
        self.assertEqual(self.manager.catalog.lease_count(), 0)

    def test_admitted_retry_survives_cache_loss_and_manager_restart(self):
        prepared = self.prepare()
        with patch.object(self.manager, "launch_worker"):
            first = self.manager.create(SMALL, "durable-create", start=True, prepared_artifact_id=prepared.artifact_id)
        self.manager.preparations.discard(prepared.artifact_id)
        self.manager.close()
        self.manager = RunManager(self.root)
        retry = self.manager.create(SMALL, "durable-create", start=True, prepared_artifact_id=prepared.artifact_id)
        self.assertEqual(first, retry)
        await_status(self.manager, first["run_id"], {"running", "completed"})
        self.assertEqual(len(self.manager.list_runs()), 1)
        self.assertEqual(self.manager.command_result("durable-create:start")["status"], "applied")
        with closing(History(self.root / "runs" / first["run_id"] / "run.sqlite", read_only=True)) as history:
            self.assertEqual(history.get_metadata("initialization_preparation")["artifact_id"], prepared.artifact_id)

    def test_missing_attached_input_never_falls_back_to_sampling(self):
        prepared = self.prepare()
        with patch.object(self.manager, "launch_worker"):
            receipt = self.manager.create(SMALL, "missing-attached", start=True, prepared_artifact_id=prepared.artifact_id)
        directory = self.root / "runs" / receipt["run_id"]
        (directory / "prepared-initialization.json").unlink()
        with patch.object(ConfigurationService, "place", side_effect=AssertionError("Unexpected resampling")):
            RunWorker(self.root, receipt["run_id"]).run()
        self.assertEqual(self.manager._row(receipt["run_id"])["status"], "failed")
        ack = self.manager.command_result("missing-attached:start")
        self.assertEqual(ack["status"], "rejected")
        self.assertEqual(ack["code"], "PREPARATION_UNAVAILABLE")
        self.assertFalse((directory / "run.sqlite").exists())
        self.assertEqual(self.manager.catalog.lease_count(), 0)

    def test_distinct_creates_keep_distinct_run_identities(self):
        prepared = self.prepare()
        rows = [self.manager.create(SMALL, key, prepared_artifact_id=prepared.artifact_id) for key in ("identity-a", "identity-b")]
        self.assertNotEqual(rows[0]["run_id"], rows[1]["run_id"])
        states = []
        for row in rows:
            await_status(self.manager, row["run_id"], {"paused"})
            with closing(History(self.root / "runs" / row["run_id"] / "run.sqlite", read_only=True)) as history:
                state = history.state_at()
                self.assertEqual(state.pop("run_id"), row["run_id"])
                states.append(state)
        self.assertEqual(*states)

    def test_direct_start_receipt_retains_placement_cause(self):
        impossible_budget = {"world": {"length": 1, "width": 1}, "population": {"humans": 2, "zombies": 0}, "placement": {"max_attempts": 2}, "execution": {"workers": 1}}
        receipt = self.manager.create(impossible_budget, "direct-failure", start=True)
        await_status(self.manager, receipt["run_id"], {"failed"})
        deadline = time.monotonic() + 5
        ack = self.manager.command_result("direct-failure:start")
        while ack["status"] == "pending" and time.monotonic() < deadline:
            time.sleep(.025)
            ack = self.manager.command_result("direct-failure:start")
        self.assertEqual(ack["status"], "rejected")
        self.assertEqual(ack["code"], "PLACEMENT_EXACT_EXHAUSTED")
        self.assertEqual(ack["details"]["attempts"], 2)
        self.assertIn("Exact joint placement exhausted", ack["error"])

    def test_http_disconnect_cancels_preparation_without_admission(self):
        config = {"world": {"length": 1, "width": 1}, "population": {"humans": 2, "zombies": 0}, "placement": {"max_attempts": 100000000}, "execution": {"workers": 1}}
        class DisconnectedRequest:
            async def receive(self):
                await asyncio.sleep(.25)
                return {"type": "http.disconnect"}
        async def exercise():
            return await asyncio.wait_for(HTTPReadController(self.readers).call(DisconnectedRequest(), lambda cancelled: self.controller.prepare({"config": config}, cancelled)), timeout=10)
        start = time.monotonic()
        response = asyncio.run(exercise())
        self.assertEqual(response.status_code, 499)
        self.assertLess(time.monotonic() - start, 5)
        self.assertEqual(self.readers.status()["active"], 0)
        self.assertEqual(self.manager.preparations.status()["artifacts"], 0)
        self.assertEqual(self.manager.list_runs(), [])

    def test_shutdown_recovers_original_prepared_admission_after_cache_loss(self):
        from zombie_sim.export_jobs import ExportJobs
        from zombie_sim.service_shutdown import ShutdownCoordinator
        prepared = self.prepare(LEGACY)
        with patch.object(self.manager, "launch_worker"):
            receipt = self.manager.create(LEGACY, "shutdown-create", start=False, prepared_artifact_id=prepared.artifact_id)
        self.manager.preparations.discard(prepared.artifact_id)
        exports = ExportJobs(self.manager)
        shutdown = ShutdownCoordinator(self.manager, self.readers, exports)
        async def exercise():
            shutdown.start("terminate", 20)
            await shutdown.task
        try:
            asyncio.run(exercise())
            self.assertEqual(shutdown.phase, "ready", shutdown.error)
            self.assertEqual(len(self.manager.list_runs()), 1)
            self.assertEqual(self.manager._row(receipt["run_id"])["status"], "terminated")
            self.assertEqual(self.manager.catalog.lease_count(), 0)
            self.assertEqual(self.manager.create(LEGACY, "shutdown-create", prepared_artifact_id=prepared.artifact_id), receipt)
        finally:
            exports.close()

    def test_service_shutdown_cancels_an_active_preparation(self):
        from zombie_sim.export_jobs import ExportJobs
        from zombie_sim.service_shutdown import ShutdownCoordinator
        config = {"world": {"length": 1, "width": 1}, "population": {"humans": 2, "zombies": 0}, "placement": {"max_attempts": 100000000}, "execution": {"workers": 1}}
        exports = ExportJobs(self.manager)
        shutdown = ShutdownCoordinator(self.manager, self.readers, exports)
        async def exercise():
            work = asyncio.create_task(asyncio.to_thread(self.controller.prepare, {"config": config}))
            try:
                deadline = time.monotonic() + 5
                while self.readers.status()["active"] == 0:
                    self.assertLess(time.monotonic(), deadline)
                    await asyncio.sleep(.02)
                shutdown.start("terminate", 10)
                await shutdown.task
                with self.assertRaises(ViewCancelled):
                    await work
                self.assertEqual(shutdown.phase, "ready", shutdown.error)
                self.assertEqual(self.manager.list_runs(), [])
                self.assertEqual(self.manager.preparations.status()["artifacts"], 0)
                self.assertEqual(self.readers.status()["processes"], [])
            finally:
                if not work.done():
                    self.readers.start_draining()
                    await asyncio.gather(work, return_exceptions=True)
        try:
            asyncio.run(exercise())
        finally:
            exports.close()

    def test_optional_nonjson_failure_details_never_strand_start_receipt(self):
        with patch.object(self.manager, "launch_worker"):
            receipt = self.manager.create(SMALL, "nonjson-start", start=True)
        def failing_factory(*args, **kwargs):
            error = RuntimeError("Original startup failure")
            error.details = {"diagnostic": object()}
            raise error
        RunWorker(self.root, receipt["run_id"], simulation_factory=failing_factory).run()
        ack = self.manager.command_result("nonjson-start:start")
        self.assertEqual(ack["status"], "rejected")
        self.assertEqual(ack["error"], "RuntimeError: Original startup failure")
        self.assertNotIn("details", ack)
        self.assertEqual(self.manager.catalog.lease_count(), 0)

    def test_attached_input_ancestors_are_synced_before_admission(self):
        import os
        prepared = self.prepare()
        synced = []
        fsync = os.fsync
        insert = self.manager.catalog.insert_run
        def observe_fsync(descriptor):
            synced.append(Path(os.readlink(f"/proc/self/fd/{descriptor}")))
            return fsync(descriptor)
        def verify_admission(run_id, directory, *args, **kwargs):
            directory = Path(directory)
            for expected in (directory, directory.parent, self.root):
                self.assertIn(expected, synced)
            self.assertLess(synced.index(directory), synced.index(directory.parent))
            self.assertLess(synced.index(directory.parent), synced.index(self.root))
            return insert(run_id, directory, *args, **kwargs)
        with patch("os.fsync", side_effect=observe_fsync), patch.object(self.manager.catalog, "insert_run", side_effect=verify_admission), patch.object(self.manager, "launch_worker"):
            receipt = self.manager.create(SMALL, "synced-input", prepared_artifact_id=prepared.artifact_id)
        self.assertEqual(self.manager._row(receipt["run_id"])["status"], "initializing")

    def test_directory_sync_failure_does_not_admit_or_leave_input(self):
        import os
        prepared = self.prepare()
        fsync = os.fsync
        def failing_fsync(descriptor):
            if Path(os.readlink(f"/proc/self/fd/{descriptor}")) == self.root / "runs":
                raise OSError("parent directory sync failed")
            return fsync(descriptor)
        with patch("os.fsync", side_effect=failing_fsync), patch.object(self.manager, "launch_worker"):
            with self.assertRaisesRegex(OSError, "parent directory sync failed"):
                self.manager.create(SMALL, "unsynced-input", prepared_artifact_id=prepared.artifact_id)
        self.assertEqual(self.manager.list_runs(), [])
        self.assertEqual(list((self.root / "runs").glob("*/prepared-initialization.json")), [])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(InitializationIntegrationChecks)
    identifiers = [test.id() for test in suite]
    start = time.monotonic()
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = {"status": "PASS" if result.wasSuccessful() else "FAIL", "tests": result.testsRun,
              "case_ids": identifiers, "elapsed_seconds": time.monotonic() - start,
              "failures": [{"case": str(test), "error": error} for test, error in result.failures + result.errors],
              "scope": "Prepared/direct semantic equality on both backends; managed recovery/admission and isolated reader cancellation; temporary workspaces only"}
    (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
