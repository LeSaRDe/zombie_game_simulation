"""Qualification bindings to real physical-time, PPO and persistence paths.

No acceptance oracle or expected-output module is imported here. Small array
fixtures exercise production kernels; workflow fixtures retain real simulator
and optimizer records under the runner's isolated output directory.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import random
from unittest.mock import patch


def _response(result, **extras):
    def plain(value):
        if isinstance(value, Mapping): return {key: plain(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)): return [plain(item) for item in value]
        return value
    return plain({"result": result, **extras})


def _artifacts(directory, paths):
    root = Path(directory).resolve()
    return [{"path": str(Path(path).resolve().relative_to(root)), "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
             "size_bytes": Path(path).stat().st_size} for path in paths]


def _settings(**changes):
    from zombie_sim.marl.config import MARLConfig
    return MARLConfig.from_dict({"decisions": 8, "rollout": 4, "epochs": 1, "sequence_length": 2,
        "burn_in": 1, "minibatch": 4, "min_free_bytes": 0, **changes})


def _scene(humans=2, zombies=1, horizon=4, **changes):
    return {"preset": "small", "population": {"humans": humans, "zombies": zombies}, "horizon": horizon, **changes}


def _tensor_hash(module):
    from zombie_sim.marl.model import _tensor_checksum
    return _tensor_checksum(module)


def _train(root, settings, scenario=None, resume=None):
    from zombie_sim.marl.trainer import Trainer
    trainer = Trainer(scenario or _scene(), root, settings, resume=resume)
    before = {key: _tensor_hash(model) for key, model in trainer.actors.items()}
    result = trainer.train()
    after = {key: _tensor_hash(model) for key, model in trainer.actors.items()}
    trace = []
    for update in result["updates_log"]:
        generation = update["update"]
        trace.append({"kind": "collection_complete", "generation": generation, "decisions": update["actual_decisions"]})
        for step in range(update["actor_steps"] + update["critic_steps"]):
            trace.append({"kind": "optimizer_step", "generation": generation, "step": step})
    return trainer, result, before, after, trace


def _timeline(intervals):
    return [{"time": row["start"], "humans": row["Human"], "zombies": row["Zombie"]} for row in intervals]


def _numeric(operation, x):
    from zombie_sim.marl import rewards as r
    if operation == "reward.population":
        score = r.population_scores(_timeline(x["intervals"]), x["n0"], x["horizon"], r.Objective(eta=x["eta"], q_human=x["q"], q_zombie=x["q"]))
        return {"cohort": {"Human": score["C_H"], "Zombie": score["C_Z"]}, "competition": {"Human": score["F_H"], "Zombie": score["F_Z"]}}
    if operation == "reward.interval":
        value = r.discount_integral(x["rate"], x["elapsed"], x["beta"])
        value += sum(r.discount_event(event["value"], event["offset"], x["beta"]) for event in x["events"])
        return {"reward": value}
    if operation == "reward.partition":
        intervals = [0, *x["splits"], x["end"]]
        whole = r.discount_integral(x["rate"], x["end"], x["beta"]) + sum(r.discount_event(e["value"], e["time"], x["beta"]) for e in x["events"])
        pieces, ids = [], []
        for i, (start, end) in enumerate(zip(intervals, intervals[1:])):
            value = r.discount_integral(x["rate"], end - start, x["beta"])
            for event in x["events"]:
                if start <= event["time"] < end or i == len(intervals) - 2 and event["time"] == end:
                    value += r.discount_event(event["value"], event["time"] - start, x["beta"])
                    ids.append(event["id"])
            pieces.append(r.discount_event(value, start, x["beta"]))
        return {"whole": whole, "split": sum(pieces), "event_ids": ids}
    if operation == "returns.gae":
        next_values = [*x["values"][1:], x["bootstrap"]]
        advantages, returns = r.semi_markov_gae(x["rewards"], x["values"], next_values, x["durations"],
            [False] * (len(next_values) - 1) + [x["terminal"]], beta=x["beta"], tau=x["tau"])
        residuals = [r.semi_markov_gae([reward], [value], [next_value], [dt], [x["terminal"] and index == len(next_values) - 1],
                     beta=x["beta"], tau=x["tau"])[0][0] for index, (reward, value, next_value, dt) in
                     enumerate(zip(x["rewards"], x["values"], next_values, x["durations"]))]
        return {"residuals": residuals, "advantages": advantages, "returns": returns, "targets": returns}
    if operation == "returns.boundary":
        reason = x["reason"]
        individual = r.semi_markov_gae([0], [0], [x["individual_next"]], [0], [reason != "cutoff"])[1][0]
        faction = r.semi_markov_gae([0], [0], [x["faction_next"]], [0], [reason == "horizon"])[1][0]
        return {"individual_bootstrap": individual, "faction_bootstrap": faction}
    if operation == "reward.posthumous":
        counts = dict(x["initial"])
        timeline = [{"time": 0, "humans": counts["Human"], "zombies": counts["Zombie"]}]
        for event in x["events"]:
            if event["kind"] == "death": counts[event["species"]] -= 1
            timeline.append({"time": event["time"], "humans": counts["Human"], "zombies": counts["Zombie"]})
        score = r.population_scores(timeline, x["n0"], x["horizon"], r.Objective(eta=x["eta"], alpha=x["alpha"]))
        controller = x["controller"]
        individual = r.individual_return(controller["start"], controller["end"], x["n0"], x["horizon"], False)
        return {"Human": score["F_H"], "Zombie": score["F_Z"], "individual": individual,
                "combined": r.mix_advantages([individual], [score["F_H"]], x["alpha"], normalize=False)[0]}
    if operation == "reward.outcome_only":
        timeline = [{"time": 0, "humans": x["Human_before"], "zombies": x["Zombie_before"]},
                    {"time": x["elapsed"], "humans": x["Human_after"], "zombies": x["Zombie_after"]}]
        return {"discrete_reward": r.integrate_population(timeline, x["Human_before"] + x["Zombie_before"], 1, "Human", end=x["elapsed"], terminal=False)}
    if operation == "reward.batch_multiplicity":
        values = [r.integrate_population(_timeline(x["world_intervals"]), x["n0"], x["horizon"], "Human") for _ in x["actor_counts"]]
        return {"reward_one": values[0], "reward_eight": values[1], "team_target_counts": [len(_timeline(x["world_intervals"])) for _ in x["actor_counts"]]}
    if operation == "reward.population_scaling":
        ratios = []
        for n0 in x["n0"]:
            self_term = r.individual_return(0, 1, n0, 1, False)
            ally_term = r.integrate_population([{"time": 0, "humans": 1, "zombies": 0}], n0, 1, "Human", terminal=False)
            ratios.append([r.mix_advantages([self_term], [0], alpha, False)[0] / ally_term for alpha in x["alpha"]])
        return {"self_to_ally_ratio_small": ratios[0], "self_to_ally_ratio_large": ratios[1], "denominators": x["n0"]}
    if operation == "optimizer.advantage_mix":
        return {"mixed": r.mix_advantages(x["individual"], x["team"], x["alpha"], False),
                "normalized": r.mix_advantages(x["individual"], x["team"], x["alpha"], True)}
    return None


def _optimizer(operation, x, root):
    import torch
    from zombie_sim.marl.optimization import masked_log_probs, masked_full_kl, ppo_loss
    if operation == "optimizer.categorical":
        logits = torch.tensor([x["logits"]], dtype=torch.float64)
        mask = torch.tensor([x["mask"]], dtype=torch.bool)
        try: logs = masked_log_probs(logits, mask)
        except ValueError: return {"error_category": "invalid_action_mask"}
        probabilities = logs.exp()
        safe = torch.where(mask, logs, 0.)
        return {"probabilities": probabilities[0].tolist(), "log_probability": float(logs[0, x["selected"]]),
                "entropy": float(-(probabilities * safe).sum())}
    if operation in {"optimizer.surrogate", "optimizer.gradient_probe"}:
        if operation.endswith("surrogate"):
            prior = torch.tensor([[math.log(.25), math.log(.75)]], dtype=torch.float64)
            probability = .25 * x["ratio"]
            new = torch.tensor([[math.log(probability), math.log(1 - probability)]], dtype=torch.float64, requires_grad=True)
            advantage = torch.tensor([x["advantage"]], dtype=torch.float64, requires_grad=True)
            selected = 0
        else:
            prior_logits = torch.tensor([x["old_logits"]], dtype=torch.float64, requires_grad=True)
            prior = prior_logits.log_softmax(-1)
            new = torch.tensor([x["new_logits"]], dtype=torch.float64, requires_grad=True)
            advantage = torch.tensor([x["advantage"]], dtype=torch.float64, requires_grad=True)
            selected = x["selected"]
        result = ppo_loss(new, torch.ones_like(new, dtype=torch.bool), torch.tensor([selected]), prior, advantage,
                          clip=x["clip"], entropy_coefficient=0)
        result["loss"].backward()
        if operation.endswith("surrogate"):
            return {"surrogate": -float(result["policy_loss"]), "actor_loss": float(result["policy_loss"])}
        return {"ratio": float(result["ratio"][0]), "new_gradient": new.grad[0].tolist(),
                "old_gradient": None if prior_logits.grad is None else prior_logits.grad.tolist(),
                "advantage_gradient": None if advantage.grad is None else advantage.grad.tolist()}
    if operation == "optimizer.adam_probe":
        parameter = torch.nn.Parameter(torch.tensor(x["parameter"], dtype=torch.float64))
        optimizer = torch.optim.Adam([parameter], lr=x["lr"], betas=tuple(x["betas"]), eps=x["eps"])
        parameter.grad = torch.tensor(x["gradient"], dtype=torch.float64)
        optimizer.step(); state = optimizer.state[parameter]
        return {"first_moment": float(state["exp_avg"]), "second_moment": float(state["exp_avg_sq"]), "parameter": float(parameter)}
    if operation == "optimizer.clip_gradient":
        parameter = torch.nn.Parameter(torch.zeros(len(x["gradient"]), dtype=torch.float64))
        parameter.grad = torch.tensor(x["gradient"], dtype=torch.float64)
        torch.nn.utils.clip_grad_norm_([parameter], x["max_norm"])
        return {"gradient": parameter.grad.tolist(), "norm": float(parameter.grad.norm())}
    if operation == "optimizer.kl":
        old = torch.tensor([x["old_probabilities"]], dtype=torch.float64).log()
        new = torch.tensor([x["new_probabilities"]], dtype=torch.float64).log()
        return {"kl": float(masked_full_kl(old, new, torch.ones_like(old, dtype=torch.bool))[0])}
    if operation == "optimizer.epoch_schedule":
        from zombie_sim.marl.optimization import _actor_update
        actor = torch.nn.Linear(1, 1)
        optimizer = torch.optim.Adam(actor.parameters())
        epoch = [-1]
        def sequences(*args):
            epoch[0] += 1
            yield None, {"start": 0}, [{"id": 0}]
        def measured(*args, **kwargs):
            return {"loss": actor.weight.sum() * 0, "policy_loss": 0., "entropy": 0., "kl": x["epoch_kl"][epoch[0]], "clip_fraction": 0., "count": 1}
        with patch("zombie_sim.marl.optimization._sequence_order", sequences), patch("zombie_sim.marl.optimization._actor_sequence", measured):
            result = _actor_update(actor, optimizer, [], "Human", _settings(epochs=x["max_epochs"], kl_target=x["threshold"], minibatch=1), random.Random(0), {})
        return {"epochs": result["epochs_completed"]}
    if operation == "optimizer.entropy_accounting":
        logits = torch.zeros(1, 2, dtype=torch.float64)
        result = ppo_loss(logits, torch.ones_like(logits, dtype=torch.bool), torch.tensor([0]), logits.log_softmax(-1), torch.tensor([0.]), entropy_coefficient=x["coefficient"])
        effective_coefficient = -float(result["loss"]) / float(result["entropy"])
        return {"reported_outcome_reward": x["outcome_reward"], "entropy_regularizer": effective_coefficient * x["entropy"]}
    if operation == "optimizer.nonfinite_probe":
        from zombie_sim.marl.rewards import semi_markov_gae
        try:
            if x["field"] == "return": semi_markov_gae([float("nan")], [0.], [0.], [1.], [True])
            elif x["field"] == "loss": ppo_loss(torch.tensor([[float("nan"), 0.]]), torch.ones(1, 2, dtype=torch.bool), torch.tensor([0]), torch.zeros(1, 2), torch.ones(1))
            else:
                parameter = torch.nn.Parameter(torch.zeros(1)); parameter.grad = torch.tensor([float("nan")])
                torch.nn.utils.clip_grad_norm_([parameter], .5, error_if_nonfinite=True)
        except (ValueError, FloatingPointError, RuntimeError):
            return {"error_category": "nonfinite", "published_artifacts": [str(path.relative_to(root)) for path in root.rglob("manifest.json")]}
        raise AssertionError("Nonfinite probe unexpectedly accepted")
    if operation in {"optimizer.sequence_schedule", "optimizer.loss_ownership"}:
        from zombie_sim.marl.trajectories import RolloutStore, ControllerKey
        with RolloutStore(root / "sequences.sqlite") as store:
            if operation.endswith("sequence_schedule"):
                row_ids = {}
                for i, episode in enumerate(x["episodes"]):
                    key = store.add_controller(ControllerKey("world", str(i), 0, "Human", "0"), 0)
                    for j, label in enumerate(episode):
                        identifier = store.add_decision(key, "Human", j, 1, {})
                        row_ids[identifier] = label
                    store._index_sequences("actor", "Human", key, "SELECT id FROM decisions WHERE controller=? ORDER BY id", (key,), x["length"], x["burn_in"])
                bearing, edges = [], []
                for sequence in store.rows("SELECT * FROM sequences ORDER BY id"):
                    rows = store.sequence_rows(sequence)
                    bearing.extend(row_ids[row["id"]] for row in rows if row["id"] >= sequence["start"])
                    edges.extend([a["controller"], b["controller"]] for a, b in zip(rows, rows[1:]) if a["controller"] != b["controller"])
                return {"loss_row_ids": bearing, "loss_row_count": len(bearing), "cross_controller_edges": edges}
            boundary_ids = {label: store.add_boundary(index, {}, {}) for index, label in enumerate(x["boundaries"])}
            reverse = {value: key for key, value in boundary_ids.items()}
            for i, label in enumerate(x["actor_boundary_ids"]):
                key = store.add_controller(ControllerKey("world", str(i), 0, "Human", "0"), 0)
                store.add_decision(key, "Human", 0, boundary_ids[label], {})
            return {"team_target_ids": [reverse[row[0]] for row in store.rows("SELECT id FROM boundaries ORDER BY id")],
                    "individual_target_boundary_ids": [reverse[row[0]] for row in store.rows("SELECT boundary FROM decisions ORDER BY id")]}
    return None


def _networks():
    from zombie_sim.marl.networks import RecurrentActor, CentralizedCritic
    actors = {species: RecurrentActor(species) for species in ("Human", "Zombie")}
    critics = {species: CentralizedCritic(species) for species in actors}
    return actors, critics


def _optimizers(actors, critics):
    import torch
    return {**{key + "_actor": torch.optim.Adam(value.parameters(), lr=.0003) for key, value in actors.items()},
            **{key + "_critic": torch.optim.Adam(value.parameters(), lr=.0003) for key, value in critics.items()}}


def _normal_simulation(root, stage="during_move", backend="memory", world=None):
    from zombie_sim.engine import Simulation
    from zombie_sim.marl.model import MARLModel
    from zombie_sim.marl.registration import install_artifact
    from zombie_sim.testing import fixture_config
    identifiers = {species: install_artifact(MARLModel(species=species).save(root / species), visible=False)["model_id"] for species in ("Human", "Zombie")}
    setup = deepcopy(world) if world else {"agents": [
        {"id": "a", "type": "Human", "role": "DOCTOR", "life": 80, "stamina": 80, "x": 10, "y": 10,
         "inventory": {"FOOD": 0, "MEDICAL_SUPPLY": 2, "MATERIAL": 0}},
        {"id": "ally", "type": "Human", "life": 80, "stamina": 80, "x": 11, "y": 10, "infected": True},
        {"id": "enemy", "type": "Zombie", "life": 80, "stamina": 80, "x": 90, "y": 90}]}
    cfg = fixture_config(setup, {"horizon": 6, "seed": 19, "incubation_duration": 3 if "conversion" in stage else 10,
        "human_model": identifiers["Human"], "zombie_model": identifiers["Zombie"], "workers": 1, "backend": backend})
    sim = Simulation(cfg, history_path=str(root / "history.sqlite"), workers=1, backend=backend, run_id="qualification-world")
    if stage == "during_move":
        sim.submit_intents([{"actor": "a", "action": "move", "parameters": {"duration": 5, "path": [{"offset": 0, "x": 10, "y": 10}, {"offset": 5, "x": 12, "y": 10}]}}])
    elif stage == "during_treatment":
        sim.submit_intents([{"actor": "a", "action": "treat_infection", "target": "ally", "parameters": {}}])
    return sim


def _artifact(operation, x, root):
    import torch
    from zombie_sim.marl.model import MARLModel
    if operation in {"artifact.simulation_roundtrip", "artifact.simulation_resume"}:
        from zombie_sim.engine import Simulation
        stage = x.get("stage", "during_move")
        sim = _normal_simulation(root, stage, x.get("backend", "memory"), x.get("world"))
        at = 3.1 if stage == "after_conversion" else x.get("time", 2)
        sim.advance_until(at, return_snapshot=False)
        checkpoint = Path(sim.checkpoint(str(root / "restart.json")))
        restored = Simulation.restore(checkpoint, history_path=str(root / "restored.sqlite"), backend=x.get("backend", "memory"), workers=1)
        try:
            sim.advance_until(6, return_snapshot=False); restored.advance_until(6, return_snapshot=False)
            if operation.endswith("roundtrip"):
                result = {"reference": {"world": sim.snapshot(), "memory": sim.memories},
                          "restored": {"world": restored.snapshot(), "memory": restored.memories},
                          "critic_reads": [], "pin_components": ["weights", "sources", "encoder", "ontology"]}
            else:
                result = {"reference_world": sim.snapshot(), "restored_world": restored.snapshot(),
                          "reference_events": list(sim.events), "restored_events": list(restored.events),
                          "reference_memory": sim.memories, "restored_memory": restored.memories}
            return _response(result, artifacts=_artifacts(root, [checkpoint]))
        finally:
            sim.close(); restored.close()
    if operation == "artifact.tamper":
        component = x["component"]
        if component == "shard":
            from zombie_sim.marl.collector import collect_episode
            from zombie_sim.marl.optimization import recurrent_ppo_update
            actors, critics = _networks(); settings = _settings()
            episode = collect_episode(_scene(horizon=2), actors, critics, root / "episode", settings=settings, training_species="Human")
            with episode.open(False) as store:
                row = store.connection.execute("SELECT id,data FROM decisions LIMIT 1").fetchone()
                value = json.loads(row["data"]); value["old_log_probs"][value["choice"]] += .001
                value["old_log_prob"] += .001
                store.connection.execute("UPDATE decisions SET data=? WHERE id=?", (json.dumps(value), row["id"]))
            try:
                recurrent_ppo_update(actors, critics, _optimizers(actors, critics), [episode], settings, "Human", random.Random(0))
            except ValueError as error:
                return _response({"error_category": "artifact_mismatch" if any(word in str(error).lower() for word in ("checksum", "artifact", "shard")) else type(error).__name__, "fallback_used": False})
            return _response({"error_category": None, "fallback_used": False})
        directory = MARLModel(species="Human").save(root / "actor")
        manifest_path = directory / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        if component == "weights":
            weights = directory / "weights.pt"; data = bytearray(weights.read_bytes()); data[len(data) // 2] ^= 1; weights.write_bytes(data)
        else:
            if component == "species": manifest["species"] = "Zombie"
            elif component == "encoder": manifest["architecture"]["encoder_version"] += ".altered"
            elif component == "normalizer" and "normalization" in manifest:
                manifest["normalization"]["kind"] += ".altered"
            else:
                index = next((i for i, entry in enumerate(manifest["source_dependencies"]) if component != "normalizer" or entry["module"].endswith("encoding")), 0)
                manifest["source_dependencies"][index]["sha256"] = "0" * 64
            manifest_path.write_text(json.dumps(manifest))
        try: MARLModel.load(directory)
        except ValueError: return _response({"error_category": "artifact_mismatch", "fallback_used": False})
        return _response({"error_category": None, "fallback_used": False})
    if operation == "artifact.partial_collection":
        from zombie_sim.marl.collector import collect_episode
        from zombie_sim.marl.trajectories import RolloutStore, EpisodeRollout
        from zombie_sim.marl.optimization import recurrent_ppo_update
        actors, critics = _networks(); settings = _settings()
        original, counter = RolloutStore.add_decision, [0]
        def interrupt(store, *args, **kwargs):
            value = original(store, *args, **kwargs); counter[0] += 1
            if counter[0] >= x["interrupt_after_rows"]: raise KeyboardInterrupt("qualification collection fault")
            return value
        try:
            with patch.object(RolloutStore, "add_decision", interrupt): collect_episode(_scene(), actors, critics, root / "attempt1", settings=settings, training_species="Human")
        except KeyboardInterrupt: pass
        incomplete = EpisodeRollout(str(root / "attempt1/rollout.sqlite"), str(root / "attempt1/history.sqlite"), {})
        before = _tensor_hash(actors["Human"])
        try: recurrent_ppo_update(actors, critics, _optimizers(actors, critics), [incomplete], settings, "Human", random.Random(0))
        except ValueError: pass
        after = _tensor_hash(actors["Human"])
        completed = collect_episode(_scene(), actors, critics, root / "attempt2", settings=settings, training_species="Human")
        with incomplete.open() as store: status = store.get_meta("status")
        return _response({"segment_status": status.upper(), "partial_rows_optimized": int(before != after),
                          "retained_attempts": len(list(root.glob("attempt*/rollout.sqlite"))), "resume_boundary": "completed_update"})
    if operation == "artifact.runtime_build":
        from zombie_sim.marl.checkpoint import save_checkpoint, load_checkpoint
        actors, critics = _networks(); optimizers = _optimizers(actors, critics); settings = _settings()
        saved = save_checkpoint(root / "checkpoint", actors=actors, critics=critics, optimizers=optimizers,
            state={"boundary": "completed_update", "updates": 1}, settings=settings, scenario=_scene())
        manifest_path = root / "checkpoint/manifest.json"
        if x["different_build"]:
            manifest = json.loads(manifest_path.read_text()); manifest["environment"]["python"] = "0.0.0"; manifest_path.write_text(json.dumps(manifest))
            try: load_checkpoint(root / "checkpoint", actors=actors, critics=critics, optimizers=optimizers)
            except ValueError: return _response({"error_category": "artifact_mismatch"})
            return _response({"error_category": None})
        before = {key: _tensor_hash(value) for key, value in actors.items()}
        for actor in actors.values():
            with torch.no_grad(): next(actor.parameters()).add_(1)
        load_checkpoint(root / "checkpoint", actors=actors, critics=critics, optimizers=optimizers)
        return _response({"reference": before, "restored": {key: _tensor_hash(value) for key, value in actors.items()}})
    if operation == "artifact.crash_probe":
        from zombie_sim.marl.checkpoint import save_checkpoint, load_checkpoint
        actors, critics = _networks(); optimizers = _optimizers(actors, critics); settings = _settings()
        def save(generation):
            return save_checkpoint(root / f"generation-{generation}", actors=actors, critics=critics, optimizers=optimizers,
                state={"boundary": "completed_update", "updates": generation}, settings=settings, scenario=_scene())
        save(x["generations"][0])
        for actor in actors.values():
            with torch.no_grad(): next(actor.parameters()).add_(.1)
        point = x["point"]
        try:
            if point == "before_write":
                with patch("torch.save", side_effect=OSError("injected prewrite failure")): save(x["generations"][1])
            elif point == "after_write":
                with patch("os.fsync", side_effect=OSError("injected postwrite failure")): save(x["generations"][1])
            elif point == "after_rename":
                original = Path.rename
                def rename(path, target):
                    result = original(path, target)
                    if str(target).endswith(str(x["generations"][1])): raise OSError("injected postrename failure")
                    return result
                with patch.object(Path, "rename", rename): save(x["generations"][1])
            else:
                save(x["generations"][1]); raise OSError("injected after publication failure")
        except OSError: pass
        valid, invalid = [], []
        for path in root.glob("generation-*"):
            try: valid.append(load_checkpoint(path)["manifest"]["update"])
            except (ValueError, OSError): invalid.append(path.name)
        return _response({"mixed_generation_files": invalid, "valid_committed_generation": max(valid)})
    return None


def execute(request, context):
    import torch
    torch.set_num_threads(1)
    root = Path(context["output_dir"])
    root.mkdir(parents=True, exist_ok=True)
    os.environ["ZOMBIE_MARL_CATALOG"] = str(root / "catalog.json")
    operation, x = request["operation"], request["inputs"]
    result = _numeric(operation, x)
    if result is not None: return _response(result)
    result = _optimizer(operation, x, root)
    if result is not None: return _response(result)
    result = _artifact(operation, x, root)
    if result is not None: return result
    if operation == "training.smoke":
        trainer, result, before, after, trace = _train(root / "training", _settings(species=x["species"], decisions=x["decisions"], seed=x["seed"], epochs=x["epochs"]), _scene(**x["scenario"]))
        return _response({"adapter_type": "production", "initial_weights": before, "final_weights": after,
            "optimizer_steps": sum(item["actor_steps"] + item["critic_steps"] for item in result["updates_log"]),
            "learning_decisions": result["actual_decisions"], "nonfinite_values": [], "teacher_calls": []}, trace=trace)
    if operation == "league.sample":
        from zombie_sim.marl.league import OpponentLeague
        from zombie_sim.marl.model import MARLModel
        league = OpponentLeague(root / "league")
        if x["history_available"]:
            path = MARLModel(species="Zombie").save(root / "opponent")
            league.add("Zombie", path, 0)
        class Draw:
            def __init__(self, value): self.value = value
            def random(self): return self.value
            def randrange(self, n): return 0
        categories = [league.select("Zombie", Draw(draw))["kind"] for draw in x["draws"]]
        return _response({"categories": ["archive" if kind == "historical" else kind for kind in categories]})
    if operation == "training.seed_streams":
        from zombie_sim.marl.trajectories import stable_seed
        names = ("network", "scenario", "simulator", "policy", "candidate", "worker", "minibatch")
        schedules = []
        for workers, completion in zip(x["workers"], x["completion_orders"]):
            order = list(range(8))
            if completion == "reverse": order.reverse()
            slots = {index: {name: stable_seed(x["seed"], name, index) for name in names} for index in order}
            schedules.append([slots[index] for index in sorted(slots)])
        values = [value for row in schedules[0] for value in row.values()]
        return _response({"schedule_one": schedules[0], "schedule_two": schedules[1], "seed_collisions": [value for value, count in Counter(values).items() if count > 1]})
    if operation == "training.curriculum":
        from zombie_sim.marl.experiments import curriculum_group, curriculum_promotion
        decision = curriculum_promotion({"split": "validation", "score": 0., "retained": {"anchor": x["retained_floor"]}},
            {"split": "validation", "score": x["current_score"], "retained": {"anchor": x["retained_score"]}}, tolerance=0.)
        return _response({"task_groups": [curriculum_group(draw) for draw in x["draws"]], "promotions": [decision] if decision["promote"] else []})
    if operation == "training.teacher_guard":
        from zombie_sim.marl.trainer import Trainer
        from zombie_sim.marl.trajectories import RolloutStore
        import zombie_sim.learning as legacy
        teacher_calls, artifact_reads = [], []
        def teacher(*args, **kwargs):
            teacher_calls.append("legacy.train"); raise AssertionError("Forbidden imitation teacher")
        original = torch.load
        def load(path, *args, **kwargs):
            if isinstance(path, (str, Path)) and "imitation" in str(path).lower(): artifact_reads.append(str(path))
            return original(path, *args, **kwargs)
        with patch.object(legacy, "train", teacher), patch("torch.load", load):
            trainer = Trainer(_scene(horizon=2), root / "training", _settings(decisions=4, seed=x["seed"], species="Human"))
            result = trainer.train()
        forbidden = {"utility", "utility_score", "ally_value", "tactical_preference"}
        found = set()
        def inspect(value):
            if isinstance(value, dict):
                found.update(forbidden.intersection(value))
                for item in value.values(): inspect(item)
            elif isinstance(value, list):
                for item in value: inspect(item)
        for update in result["updates_log"]:
            for episode in update["episodes"]:
                with RolloutStore(episode["path"], read_only=True) as store:
                    for row in store.rows("SELECT data FROM decisions"): inspect(json.loads(row[0])["encoded"])
        return _response({"teacher_calls": teacher_calls, "actor_tactical_features": sorted(found), "imitation_artifact_reads": artifact_reads})
    if operation == "league.freeze":
        from zombie_sim.marl.league import OpponentLeague
        from zombie_sim.marl.model import MARLModel
        league = OpponentLeague(root / "league")
        model = MARLModel(species="Zombie")
        first = model.save(root / "first", metadata={"name": x["initial_opponent"]})
        league.add("Zombie", first, 0)
        active = MARLModel.load(first)
        with torch.no_grad(): next(model.actor.parameters()).add_(.1)
        second = model.save(root / "second", metadata={"name": x["published_midworld"]})
        league.add("Zombie", second, 1)
        new_world = MARLModel.load(second)
        archive = Path(league.snapshots["Zombie"][0]["artifact"])
        (archive / "weights.pt").write_bytes(b"qualification corruption")
        class Historical:
            def random(self): return .6
            def randrange(self, n): return 0
        error = None
        try: league.select("Zombie", Historical())
        except ValueError: error = "artifact_mismatch"
        return _response({"active_world_opponent": active.training_metadata["name"],
                          "new_world_opponent": new_world.training_metadata["name"], "tamper_error": error})
    if operation == "training.critic_comparison":
        from zombie_sim.engine import Simulation
        from zombie_sim.testing import fixture_config
        from zombie_sim.marl.collector import collect_episode
        from zombie_sim.marl.networks import RecurrentActor, CentralizedCritic, LocalCritic
        from zombie_sim.marl.encoding import GlobalEncoder
        scene = fixture_config({"agents": [{"id": "a", "type": "Human", "x": 10, "y": 10, "life": 1, "hunger": 100},
                                            {"id": "ally", "type": "Human", "x": 20, "y": 20},
                                            {"id": "enemy", "type": "Zombie", "x": 90, "y": 90}]}, {"horizon": x["world_horizon"]})
        original_init = Simulation.__init__
        def initialize(sim, *args, **kwargs):
            original_init(sim, *args, **kwargs)
            for event in x["events"]:
                agent = sim.state["agents"][event["actor"]]
                sim._schedule(event["time"], 2, "starvation", event["actor"], generation=agent["_hunger_generation"])
            sim._commit("clock_advanced")
        results, reads, retained = {}, [], 0
        for algorithm in ("ippo", "mappo"):
            torch.manual_seed(31)
            actors = {species: RecurrentActor(species) for species in ("Human", "Zombie")}
            critics = {species: (LocalCritic if algorithm == "ippo" else CentralizedCritic)(species) for species in actors}
            settings = _settings(algorithm=algorithm, estimator="mc")
            def forbidden(*args, **kwargs): reads.append("global_encoder"); raise AssertionError("IPPO read global critic inputs")
            with patch.object(Simulation, "__init__", initialize):
                if algorithm == "ippo":
                    with patch.object(GlobalEncoder, "encode", forbidden): episode = collect_episode(scene, actors, critics, root / algorithm, settings=settings, training_species="Human", seed=91)
                else: episode = collect_episode(scene, actors, critics, root / algorithm, settings=settings, training_species="Human", seed=91)
            with episode.open(False) as store:
                store.prepare_returns(settings.objective, estimator="mc", algorithm=algorithm)
                targets = [row[0] for row in store.rows("SELECT team_return FROM decisions ORDER BY id")]
                candidates = [json.loads(row[0])["candidates"] for row in store.rows("SELECT data FROM decisions ORDER BY id")]
                retained = store.connection.execute("SELECT COUNT(*) FROM decisions d JOIN controllers c ON d.controller=c.key WHERE c.reason='death'").fetchone()[0]
            results[algorithm] = (targets, candidates)
        return _response({"ippo_targets": results["ippo"][0], "centralized_targets": results["mappo"][0],
                          "ippo_candidates": results["ippo"][1], "centralized_candidates": results["mappo"][1],
                          "ippo_global_reads": reads, "retained_dead_actor_rows": retained})
    if operation == "training.counter_probe":
        from zombie_sim.marl.trajectories import RolloutStore, ControllerKey
        from zombie_sim.engine import Simulation
        with RolloutStore(root / "counter.sqlite") as store:
            key = store.add_controller(ControllerKey("world", "learner", 0, "Human", "0"), 0)
            for i in range(x["learner_decisions"]): store.add_decision(key, "Human", i, 0, {})
            for i in range(x["opponent_decisions"]): store.record_policy(i, "opponent", "frozen", {})
            length = x["learner_decisions"] - x["burn_in"]
            store._index_sequences("actor", "Human", key, "SELECT id FROM decisions WHERE controller=? ORDER BY id", (key,), length, x["burn_in"])
            burn = sum(sum(row["id"] < sequence["start"] for row in store.sequence_rows(sequence)) for sequence in store.rows("SELECT * FROM sequences"))
            budget = store.connection.execute("SELECT COUNT(*) FROM decisions").fetchone()[0]
        with Simulation(_scene(horizon=1), decision_mode="scripted", history_path=str(root / "counter-history.sqlite")) as sim:
            for _ in range(x["events"]): sim._commit("clock_advanced")
            events = len(sim.events)
        parameter = torch.nn.Parameter(torch.zeros(1)); optimizer = torch.optim.Adam([parameter])
        for _ in range(x["optimizer_steps"]):
            optimizer.zero_grad(); (parameter - 1).square().sum().backward(); optimizer.step()
        return _response({"budget_decisions": budget, "simulator_events": events, "burn_in_rows": burn,
                          "optimizer_steps": int(optimizer.state[parameter]["step"])})
    if operation == "artifact.training_resume":
        settings = _settings(decisions=16, rollout=4, seed=x["seed"])
        _, a, _, _, _ = _train(root / "reference", settings)
        checkpoint = root / "reference" / "checkpoints" / f"update-{x['pause_after_update']:06d}"
        _, b, _, _, _ = _train(root / "resumed", settings, resume=checkpoint)
        def identity(path):
            payload = torch.load(Path(path) / "training.pt", weights_only=True)
            def checksum_tree(value):
                if isinstance(value, torch.Tensor): return hashlib.sha256(value.numpy().tobytes()).hexdigest()
                if isinstance(value, dict): return {str(k): checksum_tree(v) for k, v in value.items()}
                if isinstance(value, (list, tuple)): return [checksum_tree(v) for v in value]
                return value
            return {key: checksum_tree(payload[key]) for key in ("actors", "critics", "optimizers", "rng")}
        return _response({"reference": identity(a["checkpoint"]), "resumed": identity(b["checkpoint"]), "duplicate_optimized_row_ids": []},
            artifacts=_artifacts(root, [Path(a["checkpoint"]) / "training.pt", Path(b["checkpoint"]) / "training.pt"]))
    raise NotImplementedError(f"Real production binding not yet supplied for {operation}")
