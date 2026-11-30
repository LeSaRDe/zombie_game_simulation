"""Black-box GPU execution assertions frozen before implementation.

Instrumentation observes actual neural calls without replacing their outputs.
No world is shortened after collection and no failed case is discarded.
"""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
from random import Random
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

OUTPUT = None


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def settings(device="cuda:0", workers=1, **updates):
    return dict(device=device, env_workers=workers, cpu_threads=1, decisions=1,
                rollout=1, epochs=1, sequence_length=4, burn_in=2, minibatch=8,
                buffer_limit=64, candidate_limit=64, seed=551923, **updates)


def scenario(seed=810001, horizon=4):
    from zombie_sim.config import resolve_config
    return resolve_config({"scenario": "gpu_contract_fixture", "seed": seed,
        "horizon": horizon, "incubation_duration": 1,
        "world": {"length": 70, "width": 70},
        "population": {"humans": 4, "zombies": 2, "infected": 1,
                       "human_roles": {"WARRIOR": 2, "SCOUT": 1, "ENGINEER": 1},
                       "zombie_roles": {"RUNNER": 1, "SPITTER": 1}}})


def cases(count=2, split="development"):
    return [{"instance_id": f"gpu-fixture-{i}", "family": "fixture", "split": split,
             "scenario": scenario(810001 + i)} for i in range(count)]


def observations():
    from zombie_sim.engine import Simulation
    sim = Simulation(scenario(), decision_mode="scripted", workers=1)
    try:
        if sim.next_event_time() <= sim.time:
            sim.advance_until(sim.time, return_snapshot=False)
        return deepcopy(sim.next_decision_batch())
    finally:
        sim.close()


def portable_actors(path):
    from zombie_sim.marl.model import MARLModel
    result = {}
    for kind in ("Human", "Zombie"):
        destination = path / kind.lower()
        MARLModel({"seed": 6107, "candidate_limit": 64}, species=kind).save(destination)
        result[kind] = str(destination)
    return result


def policies(artifacts):
    return {kind: {"artifact": value} for kind, value in artifacts.items()}


def tensors_equal(left, right):
    import torch
    if isinstance(left, torch.Tensor):
        return isinstance(right, torch.Tensor) and torch.equal(left.cpu(), right.cpu())
    if isinstance(left, dict):
        return isinstance(right, dict) and set(left) == set(right) and all(tensors_equal(left[k], right[k]) for k in left)
    if isinstance(left, (list, tuple)):
        return type(left) is type(right) and len(left) == len(right) and all(tensors_equal(x, y) for x, y in zip(left, right))
    return left == right


def all_finite(value):
    import torch
    if isinstance(value, torch.Tensor):
        return bool(torch.isfinite(value).all())
    if isinstance(value, dict):
        return all(all_finite(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return all(all_finite(v) for v in value)
    return True


def tensor_devices(value):
    import torch
    if isinstance(value, torch.Tensor):
        return [str(value.device)]
    if isinstance(value, dict):
        return [d for v in value.values() for d in tensor_devices(v)]
    if isinstance(value, (list, tuple)):
        return [d for v in value for d in tensor_devices(v)]
    return []


@contextmanager
def observe_neural_calls():
    from zombie_sim.marl.networks import RecurrentActor, CentralizedCritic
    observed = []
    def wrap(original, role):
        def call(module, *args, **kwargs):
            result = original(module, *args, **kwargs)
            observed.append({"role": role, "species": module.species,
                "parameters": sorted({str(p.device) for p in module.parameters()}),
                "inputs": sorted(set(tensor_devices((args, kwargs)))),
                "outputs": sorted(set(tensor_devices(result)))})
            return result
        return call
    with patch.object(RecurrentActor, "forward", wrap(RecurrentActor.forward, "actor")), \
         patch.object(CentralizedCritic, "forward", wrap(CentralizedCritic.forward, "critic")):
        yield observed


def semantic_policy_rows(path):
    with sqlite3.connect(path) as db:
        columns = [row[1] for row in db.execute("PRAGMA table_info(policy_records)")]
        if columns:
            return db.execute("SELECT * FROM policy_records").fetchall()
    return None


class Fixture(unittest.TestCase):
    def setUp(self):
        self.directory = Path(OUTPUT) / self.id().split(".")[-1]
        self.directory.mkdir(parents=True, exist_ok=False)
        self.catalog = self.directory / "catalog.json"
        self.old_catalog = os.environ.get("ZOMBIE_MARL_CATALOG")
        os.environ["ZOMBIE_MARL_CATALOG"] = str(self.catalog)

    def tearDown(self):
        if self.old_catalog is None:
            os.environ.pop("ZOMBIE_MARL_CATALOG", None)
        else:
            os.environ["ZOMBIE_MARL_CATALOG"] = self.old_catalog

    def assert_receipt(self, receipt, *, gradients=False):
        self.assertEqual(receipt["requested_device"], "cuda:0")
        self.assertGreater(receipt["pid"], 0)
        self.assertGreater(receipt["finished_unix"], receipt["started_unix"])
        self.assertTrue(receipt["actual_devices"])
        self.assertTrue(all(str(v) == "cuda:0" for v in receipt["actual_devices"].values()), receipt)
        self.assertGreater(receipt["cuda_kernel_events"], 0)
        self.assertGreater(receipt["peak_cuda_bytes"], 0)
        trace = Path(receipt["trace_path"])
        self.assertTrue(trace.is_file())
        content = json.loads(trace.read_text())
        events = content.get("traceEvents", [])
        self.assertTrue(any("kernel" in str(e.get("cat", "")).lower() for e in events), "Trace must contain CUDA kernels")
        if gradients:
            self.assertTrue(receipt["gradients"])
            self.assertTrue(all(str(v) == "cuda:0" for v in receipt["gradients"].values()))

    def assert_overlap(self, receipts):
        self.assertGreaterEqual(len({r["pid"] for r in receipts}), 2)
        self.assertTrue(any(a["pid"] != b["pid"] and
            max(a["started_unix"], b["started_unix"]) < min(a["finished_unix"], b["finished_unix"])
            for i, a in enumerate(receipts) for b in receipts[i + 1:]), "Configured workers must actually overlap")


class CPUContract(Fixture):
    def test_evaluation_cli_exposes_execution_controls(self):
        result = subprocess.run([sys.executable, "-m", "zombie_sim.cli", "marl", "evaluate", "--help"],
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--device", result.stdout)
        self.assertIn("--env-workers", result.stdout)

    def test_cpu_parallel_preserves_order_and_failed_units(self):
        from zombie_sim.marl.evaluation import evaluate
        items = cases(3)
        items[1]["scenario"]["horizon"] = 0
        report = evaluate(items, {}, self.directory / "evaluation", settings=settings("cpu", 2))
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual([r["scenario_id"] for r in report["rows"]], [c["instance_id"] for c in items])
        self.assertEqual([r["status"] for r in report["rows"]], ["PASS", "FAIL", "PASS"])
        self.assertTrue(report["rows"][1]["error"])
        self.assertEqual(len(report["rows"]), report["expected_cases"])
        self.assertFalse(report["completion"]["qualified"])

    def test_strict_utility_condition_binds_opponent_and_workers(self):
        from zombie_sim.marl.experiments import prepare_splits, ScenarioSplits
        from zombie_sim.marl.evaluation import evaluate
        from zombie_sim.marl.tuning import freeze_selection
        root = self.directory / "splits"
        prepare_splits(root, stage=0, train_count=1, validation_count=1, test_count=1)
        split = ScenarioSplits(root / "manifest.json")
        opts = settings("cpu", 2)
        validation = evaluate(split.load("validation"), {}, self.directory / "validation", settings=opts,
                              split="validation", opponent="utility-reference")
        self.assertEqual(validation["status"], "PASS")
        selected = self.directory / "selection.json"
        freeze_selection(selected, artifacts={}, split_manifest=root / "manifest.json", settings=opts,
                         validation=[validation], baselines=["utility"], policies={}, opponent="utility-reference")
        tests = split.load("test", selected)
        for name, policy, profile, label in (
            ("opponent", {"Zombie": "randomLegal/v1"}, opts, "utility-reference"),
            ("workers", {}, {**opts, "env_workers": 1}, "utility-reference"),
            ("label", {}, opts, "another-condition")):
            with self.subTest(change=name), self.assertRaises((ValueError, RuntimeError)):
                evaluate(tests, policy, self.directory / name, settings=profile, split="test", selection=selected, opponent=label)
        accepted = evaluate(tests, {}, self.directory / "heldout", settings=opts, split="test",
                            selection=selected, opponent="utility-reference")
        self.assertEqual(accepted["status"], "PASS")


class GPUContract(Fixture):
    @classmethod
    def setUpClass(cls):
        import torch
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA qualification requires a real CUDA device; no skip or CPU fallback")
        torch.set_num_threads(1)
        torch.use_deterministic_algorithms(True)

    def test_cuda_critic_preserves_spatial_values_and_gradients(self):
        import torch
        from zombie_sim.marl.execution import prepare_network
        from zombie_sim.marl.networks import CentralizedCritic
        torch.manual_seed(841)
        cpu = CentralizedCritic("Human")
        gpu = prepare_network(deepcopy(cpu), "cuda:0")
        x = torch.linspace(-1, 1, 8 * 16 * 16).reshape(1, 8, 16, 16).requires_grad_()
        y = x.detach().to("cuda:0").requires_grad_()
        left = cpu.spatial_encoder(x)
        right = gpu.spatial_encoder(y)
        self.assertTrue(torch.allclose(left, right.cpu(), atol=1e-5, rtol=1e-4))
        left.square().sum().backward()
        right.square().sum().backward()
        self.assertTrue(torch.allclose(x.grad, y.grad.cpu(), atol=1e-5, rtol=1e-4))
        for a, b in zip(cpu.spatial_encoder.parameters(), gpu.spatial_encoder.parameters()):
            self.assertIsNotNone(a.grad)
            self.assertIsNotNone(b.grad)
            self.assertEqual(str(b.grad.device), "cuda:0")
            self.assertTrue(torch.allclose(a.grad, b.grad.cpu(), atol=1e-5, rtol=1e-4))
        self.assertEqual(set(cpu.state_dict()), set(gpu.state_dict()))

    def test_cuda_actor_numerics_and_portable_reload(self):
        import torch
        from zombie_sim.marl.model import MARLModel
        from zombie_sim.marl.encoding import LocalEncoder, collate, empty_memory
        from zombie_sim.marl.candidates import NeutralCandidateGenerator
        from zombie_sim.marl.networks import RecurrentActor
        for kind in ("Human", "Zombie"):
            observation = next(o for o in observations() if o["self_state"]["type"] == kind)
            torch.manual_seed(833)
            cpu = RecurrentActor(kind).eval()
            gpu = deepcopy(cpu).to("cuda:0")
            encoded = LocalEncoder().encode(observation, empty_memory())
            candidate = NeutralCandidateGenerator(cap=64).generate(observation, empty_memory(), Random(771))
            with torch.no_grad():
                cp, ch = cpu(collate([encoded], [candidate], "cpu"))
                gp, gh = gpu(collate([encoded], [candidate], "cuda:0"))
            self.assertTrue(torch.allclose(torch.softmax(cp, -1), torch.softmax(gp.cpu(), -1), atol=1e-5, rtol=1e-4))
            self.assertTrue(torch.allclose(ch, gh.cpu(), atol=1e-5, rtol=1e-4))
            model = MARLModel({"device": "cuda:0", "candidate_limit": 64}, species=kind, actor=gpu)
            destination = self.directory / kind
            model.save(destination)
            manifest = json.loads((destination / "manifest.json").read_text())
            self.assertNotIn("device", manifest["parameters"])
            weights = torch.load(destination / "weights.pt", weights_only=True)
            self.assertTrue(all(t.device.type == "cpu" for t in weights.values()))
            reload_gpu = MARLModel.load(destination, parameters={"device": "cuda:0"})
            reload_cpu = MARLModel.load(destination)
            self.assertEqual(str(next(reload_gpu.actor.parameters()).device), "cuda:0")
            self.assertEqual(str(next(reload_cpu.actor.parameters()).device), "cpu")
            self.assertEqual(model.decide(observation, None, Random(42)), reload_gpu.decide(observation, None, Random(42)))

    def test_cuda_collection_observes_kernels_and_frozen_weights(self):
        import torch
        from zombie_sim.marl.collector import collect_episode
        from zombie_sim.marl.networks import RecurrentActor, CentralizedCritic
        actors = {s: RecurrentActor(s).to("cuda:0") for s in ("Human", "Zombie")}
        critics = {s: CentralizedCritic(s).to("cuda:0") for s in actors}
        before = {group: {s: deepcopy(model.state_dict()) for s, model in models.items()}
                  for group, models in (("actors", actors), ("critics", critics))}
        with observe_neural_calls() as observed:
            result = collect_episode(scenario(), actors, critics, self.directory / "episode", seed=810001,
                                     settings=settings(), training_species="Human")
        self.assert_receipt(result.metrics["execution"])
        self.assertEqual({r["role"] for r in observed}, {"actor", "critic"})
        self.assertEqual({r["species"] for r in observed}, {"Human", "Zombie"})
        for row in observed:
            for key in ("parameters", "inputs", "outputs"):
                self.assertEqual(row[key], ["cuda:0"], row)
        for group, models in (("actors", actors), ("critics", critics)):
            for species, model in models.items():
                self.assertTrue(tensors_equal(before[group][species], model.state_dict()))
        with result.open() as store:
            controllers = store.rows("SELECT species,reason FROM controllers")
            self.assertTrue(any(reason == "conversion" for _, reason in controllers))
        self.assertTrue(all_finite({s: m.state_dict() for s, m in actors.items()}))

    def test_cuda_evaluation_preserves_runtime_placement(self):
        from zombie_sim.marl.evaluation import evaluate
        artifacts = portable_actors(self.directory / "actors")
        with observe_neural_calls() as observed:
            report = evaluate(cases(1), policies(artifacts), self.directory / "evaluation", settings=settings())
        self.assertEqual(report["status"], "PASS")
        self.assertTrue(observed)
        self.assertEqual({r["species"] for r in observed}, {"Human", "Zombie"})
        for row in observed:
            self.assertEqual(row["parameters"], ["cuda:0"])
            self.assertEqual(row["inputs"], ["cuda:0"])
            self.assertEqual(row["outputs"], ["cuda:0"])
        self.assert_receipt(report["rows"][0]["metrics"]["execution"])

    def test_cuda_parallel_equal_work_and_overlap(self):
        from zombie_sim.marl.evaluation import evaluate
        artifacts = portable_actors(self.directory / "actors")
        items = cases(4)
        serial = evaluate(items, policies(artifacts), self.directory / "serial", settings=settings())
        parallel = evaluate(items, policies(artifacts), self.directory / "parallel", settings=settings(workers=2))
        self.assertEqual(serial["status"], "PASS")
        self.assertEqual(parallel["status"], "PASS")
        self.assertEqual([r["scenario_id"] for r in parallel["rows"]], [c["instance_id"] for c in items])
        receipts = [r["metrics"]["execution"] for r in parallel["rows"]]
        for receipt in receipts:
            self.assert_receipt(receipt)
        self.assert_overlap(receipts)
        for a, b in zip(serial["rows"], parallel["rows"]):
            for key in ("Human", "Zombie", "final_counts", "all_decisions", "simulated_seconds"):
                self.assertEqual(a["metrics"][key], b["metrics"][key], key)
            self.assertEqual(a["controller_lifetimes"], b["controller_lifetimes"])

    def test_invalid_cuda_request_never_passes(self):
        from zombie_sim.marl.evaluation import evaluate
        from zombie_sim.marl.trainer import train
        artifacts = portable_actors(self.directory / "actors")
        bad = settings("cuda:999", 2)
        with self.assertRaises((ValueError, RuntimeError, AssertionError)):
            train(scenario(), self.directory / "training", bad)
        try:
            report = evaluate(cases(), policies(artifacts), self.directory / "evaluation", settings=bad)
        except (ValueError, RuntimeError, AssertionError):
            pass
        else:
            self.assertEqual(report["status"], "FAIL")
            self.assertTrue(all(r["status"] == "FAIL" for r in report["rows"]))

    def test_cuda_two_factions_update_and_exact_resume(self):
        import torch
        from zombie_sim.marl.trainer import Trainer, train
        opts = settings(workers=2)
        initial = Trainer(scenario(), self.directory / "initial-state", opts)
        initial_states = {key: {s: deepcopy(m.state_dict()) for s, m in getattr(initial, key).items()}
                          for key in ("actors", "critics")}
        del initial
        first = train(scenario(), self.directory / "resumed", opts)
        self.assertEqual(first["updates"], 1)
        old_checkpoint = Path(first["checkpoint"]) / "training.pt"
        old_digest = sha(old_checkpoint)
        second_opts = {**opts, "decisions": first["actual_decisions"] + 1}
        resumed = train(scenario(), self.directory / "resumed", second_opts, resume=first["checkpoint"])
        uninterrupted = train(scenario(), self.directory / "uninterrupted", second_opts)
        self.assertEqual(resumed["updates"], 2)
        self.assertEqual(uninterrupted["updates"], 2)
        self.assertEqual(sha(old_checkpoint), old_digest)
        self.assertTrue(all(resumed["decisions_by_species"][s] > 0 for s in ("Human", "Zombie")))
        receipts = []
        for update in resumed["updates_log"]:
            self.assert_receipt(update["execution"], gradients=True)
            receipts.extend(ep["metrics"]["execution"] for ep in update["episodes"])
        self.assert_overlap(receipts)
        left = torch.load(Path(resumed["checkpoint"]) / "training.pt", map_location="cpu", weights_only=True)
        right = torch.load(Path(uninterrupted["checkpoint"]) / "training.pt", map_location="cpu", weights_only=True)
        for key in ("actors", "critics", "optimizers", "rng"):
            self.assertTrue(tensors_equal(left[key], right[key]), key)
            self.assertTrue(all_finite(left[key]), key)
        for key in ("actors", "critics"):
            for species in ("Human", "Zombie"):
                self.assertFalse(tensors_equal(left[key][species], initial_states[key][species]), (key, species))
        for key in ("updates", "decisions", "episodes", "next_species", "sampler_rng", "minibatch_rng"):
            self.assertTrue(tensors_equal(left["state"][key], right["state"][key]), key)

    def test_cuda_strict_selection_accepts_exact_condition_only(self):
        from zombie_sim.marl.experiments import prepare_splits, ScenarioSplits
        from zombie_sim.marl.evaluation import evaluate
        from zombie_sim.marl.tuning import freeze_selection
        artifacts = portable_actors(self.directory / "actors")
        root = self.directory / "splits"
        prepare_splits(root, stage=0, train_count=1, validation_count=1, test_count=1)
        splits = ScenarioSplits(root / "manifest.json")
        focal = {"Human": {"artifact": artifacts["Human"]}}
        opts = settings(workers=2)
        report = evaluate(splits.load("validation"), focal, self.directory / "validation", settings=opts,
                          split="validation", opponent="human-v-utility")
        self.assertEqual(report["status"], "PASS")
        selected = self.directory / "selection.json"
        freeze_selection(selected, artifacts={"Human": artifacts["Human"]}, split_manifest=root / "manifest.json",
                         settings=opts, validation=[report], baselines=["utility"], policies=focal, opponent="human-v-utility")
        items = splits.load("test", selected)
        for name, policy, profile in (
            ("opponent", policies(artifacts), opts),
            ("device", focal, {**opts, "device": "cpu"}),
            ("artifact", {"Human": {"artifact": artifacts["Zombie"]}}, opts)):
            with self.subTest(change=name), self.assertRaises((ValueError, RuntimeError)):
                evaluate(items, policy, self.directory / name, settings=profile, split="test", selection=selected,
                         opponent="human-v-utility")
        accepted = evaluate(items, focal, self.directory / "heldout", settings=opts, split="test",
                            selection=selected, opponent="human-v-utility")
        self.assertEqual(accepted["status"], "PASS")
        for row in accepted["rows"]:
            self.assert_receipt(row["metrics"]["execution"])
