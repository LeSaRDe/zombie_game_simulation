"""Complete-world, frozen-batch collection through the authoritative simulator."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import asdict
import json
import math
import os
from pathlib import Path
import random
import shutil
import time

from .trajectories import ControllerKey, EpisodeRollout, RolloutStore, dumps, number, stable_seed


def _disk_guard(directory, minimum):
    from .resources import check_storage
    try:check_storage(directory,minimum_free_bytes=minimum,usage=shutil.disk_usage)
    except OSError as exc:
        raise OSError(f"Collection stopped before disk exhaustion; {minimum} bytes reserve required; resume from the last completed update") from exc


def _world(sim):
    """Read current critic inputs without materializing archived world records."""
    view = sim.world_view
    agents = {aid: sim._view_agent(aid) for aid in view["agents"]}
    active = {a.get("active_action") for a in agents.values() if a.get("active_action")}
    occurrences = view["occurrences"]
    # A dated read view encodes only each requested collection. The engine does
    # not advance while this helper runs; its projected agents retain the same
    # exact-time semantics as the previous whole-world record reads.
    return {"time": str(sim.time), "horizon": str(sim.horizon), "world": view["world"],
            "agents": agents, "barriers": dict(view["barriers"].items()),
            "stockpiles": dict(view["stockpiles"].items()), "remains": dict(view["remains"].items()),
            "signals": dict(view["signals"].items()),
            "episodes": {key: value for key, value in view["episodes"].items() if value.get("outcome") == "ONGOING"},
            "occurrences": {key: occurrences[key] for key in active if key in occurrences}}


def _draw(log_probs, rng):
    draw, cumulative = rng.random(), 0.
    for index, log_probability in enumerate(log_probs):
        cumulative += math.exp(log_probability)
        if draw < cumulative:
            return index
    return max(index for index, value in enumerate(log_probs) if math.isfinite(value))


def collect_episode(scenario, actors, critics=None, output_dir=None, seed=0, settings=None,
                    training_species=None, opponents=None, policy_version=0, metadata=None):
    """Collect every eligible member; never cut a world to fit a decision target.

    ``actors`` maps species to RecurrentActor or a deployed MARLModel. A missing
    actor uses its ordinary configured policy, or an explicit ``opponents`` model.
    Passing no critics supports evaluation without privileged actor inputs.
    """
    import torch
    from zombie_sim.engine import Simulation
    from zombie_sim.policies import create_model
    from .config import MARLConfig
    from .candidates import NeutralCandidateGenerator
    from .encoding import LocalEncoder, GlobalEncoder, collate, collate_global, update_dated_memory
    from .execution import configure_execution, prepare_network, ExecutionProbe

    settings = settings if isinstance(settings, MARLConfig) else MARLConfig.from_dict(settings or {})
    device = configure_execution(settings.device, settings.cpu_threads)
    critics, opponents = critics or {}, dict(opponents or {})
    input_actors = dict(actors)
    actors = {species: getattr(actor, "actor", actor) for species, actor in actors.items() if actor is not None}
    actors = {species: prepare_network(actor, device) for species, actor in actors.items()}
    critics = {species: prepare_network(critic, device) for species, critic in critics.items()}
    for actor in actors.values():
        actor.eval()
    for critic in critics.values():
        critic.eval()
    directory = Path(output_dir or f"marl-episode-{seed}").resolve()
    directory.mkdir(parents=True, exist_ok=True)
    _disk_guard(directory, settings.min_free_bytes)
    if (directory / "rollout.sqlite").exists():
        raise FileExistsError("Episode outputs are immutable; choose a fresh output directory")
    started, cpu_started = time.monotonic(), time.process_time()
    store = RolloutStore(directory / "rollout.sqlite")
    config = deepcopy(scenario)
    config["seed"] = int(seed)
    config["decision_mode"] = "scripted"
    sim = None
    metrics = {}
    execution = ExecutionProbe(device, directory, "collection")
    try:
        # A behavior snapshot must precede collection: post-update weights cannot
        # explain the old probabilities or restart the recorded private memory.
        from .model import MARLModel
        from .registration import install_artifact, install_behavior_model, catalog_path
        from .checkpoint import fingerprint
        behavior_models, assignments = {}, {}
        behavior_root = Path((metadata or {}).get("behavior_directory", directory / "behavior"))
        for species in ("Human", "Zombie"):
            supplied = input_actors.get(species) if species in actors else opponents.get(species)
            if supplied is None:
                continue
            if species in actors and not isinstance(supplied, MARLModel):
                supplied = MARLModel({"candidate_limit": settings.candidate_limit}, species=species, actor=actors[species])
            if isinstance(supplied, MARLModel):
                manifest = supplied.manifest()
                parameters = supplied.parameters.to_record()
                for key in ("artifact", "device", "training_metadata", "training_status"):
                    parameters.pop(key, None)
                training_status = (metadata or {}).get("behavior_status", {}).get(species, supplied.training_status)
                identity = {"tensor": manifest["tensor_checksum"], "parameters": parameters,
                            "dependencies": manifest["dependencies"], "training_status": training_status}
                destination = behavior_root / species.lower() / fingerprint(identity)
                # Several environment processes may publish the same frozen
                # behavior. Directory existence alone is not a commit marker.
                import fcntl
                destination.parent.mkdir(parents=True, exist_ok=True)
                with destination.with_suffix(".lock").open("a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    if not (destination / "manifest.json").exists():
                        supplied.save(destination, training_status=training_status, metadata={"purpose": "frozen episode behavior"})
                    entry = install_artifact(destination, visible=False)
            else:
                entry = install_behavior_model(supplied, species)
            if isinstance(supplied, MARLModel) and device.startswith("cuda"):
                # Keep the actor export portable, but bind runtime placement in
                # the configured behavior ID. Conversion and history replay use
                # this same assignment, rather than a CPU-default reload.
                pinned = create_model(entry["model_id"], {"device": device})
                entry = install_behavior_model(pinned, species)
            pinned = create_model(entry["model_id"])
            assignments[species] = entry["model_id"]
            if species in actors:
                behavior_models[species] = pinned
            else:
                opponents[species] = pinned
            config["human_model" if species == "Human" else "zombie_model"] = entry["model_id"]
            for agent in config.get("agents", []):
                if agent.get("type", "Human") == species:
                    agent["model_assignment"] = {"model_id": entry["model_id"]}
        for species, actor in actors.items():
            execution.register("actor/" + species, actor)
        for species, critic in critics.items():
            execution.register("critic/" + species, critic)
        for species, model in opponents.items():
            if isinstance(model, MARLModel):
                execution.register("opponent/" + species, model.actor)
        store.set_meta("behavior_assignments", assignments)
        store.set_meta("behavior_catalog", str(catalog_path()))
        sim = Simulation(config, decision_mode="scripted", workers=1, backend="memory", history_path=str(directory / "history.sqlite"),
                         run_id=f"marl-{seed}-{policy_version}")
        horizon, n0 = number(sim.horizon), len(sim.world_view["agents"])
        if horizon <= 0 or n0 <= 0:
            raise ValueError("Training episodes require a positive finite horizon and initial population")
        versions = {species: str(policy_version) if species in actors else "utility" for species in ("Human", "Zombie")}
        versions.update((metadata or {}).get("policy_versions", {}))
        store.set_meta("schema", "zombie-marl/episode-v1")
        store.set_meta("status", "collecting")
        store.set_meta("scenario", scenario)
        store.set_meta("metadata", metadata or {})
        store.set_meta("seed", seed)
        store.set_meta("policy_versions", versions)
        store.set_meta("n0", n0)
        store.set_meta("horizon", horizon)
        store.set_meta("settings", settings.to_dict())
        store.set_meta("training_species", training_species)
        store.set_meta("history_path", str(directory / "history.sqlite"))
        generator, encoder, global_encoder = NeutralCandidateGenerator(cap=settings.candidate_limit), LocalEncoder(), GlobalEncoder()
        controllers, generations, pending = {}, {}, {}
        memories, policy_rngs, candidate_rngs, opponent_models = {}, {}, {}, {}
        local_critic_hidden = {}
        team_hidden = {species: None for species in critics}
        counters, role_counts, action_counts, duration_counts, outcomes = Counter(), Counter(), Counter(), Counter(), Counter()
        audit = Counter()
        prior_event = 0

        def synchronize(at, terminal=False):
            # Synchronization changes collector state only. Reuse one detached
            # agent collection from this committed revision, rather than encode
            # the entire world (including all past actions) for every identity.
            view = sim.world_view
            agents = dict(view["agents"].items())
            run_id = view["run_id"]
            for aid, current in list(controllers.items()):
                agent = agents[aid]
                reason = "death" if agent["life"] <= 0 else "conversion" if agent["type"] != current["species"] else "horizon" if terminal else None
                if reason:
                    if aid in pending:
                        store.end_decision(pending.pop(aid), at, terminal=True)
                    store.end_controller(current["key"], at, reason)
                    controllers.pop(aid)
                    memories.pop(aid, None)
                    policy_rngs.pop(aid, None)
                    candidate_rngs.pop(aid, None)
                    local_critic_hidden.pop(aid, None)
            if terminal:
                return
            for aid, agent in agents.items():
                if agent["life"] <= 0 or aid in controllers:
                    continue
                generation = generations.get(aid, -1) + 1
                generations[aid] = generation
                key = ControllerKey(run_id, aid, generation, agent["type"], versions[agent["type"]])
                controllers[aid] = {"key": store.add_controller(key, at), "species": agent["type"], "generation": generation}
                policy_rngs[aid] = random.Random(stable_seed(seed, "policy", aid, generation))
                candidate_rngs[aid] = random.Random(stable_seed(seed, "candidate", aid, generation))
                counters["controller_starts"] += 1
                if generation:
                    counters["converted_controller_starts"] += 1

        def record_events():
            nonlocal prior_event
            # Read in small pages even when a densely simultaneous event creates many records.
            while prior_event < len(sim.events):
                stop = min(len(sim.events), prior_event + 128)
                for event in sim.events[prior_event:stop]:
                    kind = event.get("kind")
                    if kind in {"conversion", "death", "infection", "cure", "healing", "inventory_transfer"}:
                        counters[kind] += 1
                    if kind == "action_result":
                        outcomes[event.get("result", event.get("outcome", "UNKNOWN"))] += 1
                    if kind == "intent_rejected":
                        counters["rejected_actions"] += 1
                prior_event = stop

        def boundary(at):
            data, values, embeddings = {"species": {}, "exact_time": str(sim.time), "revision": sim.revision}, {}, {}
            world = _world(sim) if critics and settings.algorithm != "ippo" else None
            for species, critic in critics.items():
                if settings.algorithm == "ippo":
                    continue
                encoded = global_encoder.encode(world, species, policy_versions=versions)
                before = team_hidden[species]
                with torch.no_grad():
                    result = critic(collate_global([encoded], device=settings.device), before)
                team_hidden[species] = result["hidden"].detach()
                embeddings[species] = result["embedding"].detach()
                values[species] = float(result["team_value"].reshape(-1)[0])
                data["species"][species] = {"encoded": encoded.to_record(),
                    "hidden": None if before is None else before.detach().cpu().reshape(-1).tolist()}
                counters[f"{species}_team_critic_steps"] += 1
            return store.add_boundary(at, data, values), values, embeddings

        if sim.next_event_time() <= sim.time:
            sim.advance_until(sim.time, return_snapshot=False)
        store.population(number(sim.time), sim.world_view["agents"])
        synchronize(number(sim.time))
        while sim.time < sim.horizon and any(a["life"] > 0 for a in sim.world_view["agents"].values()):
            at = number(sim.time)
            observations = sim.next_decision_batch()
            if observations:
                # The engine supplied all observations before any intent is admitted.
                batch_id, values, embeddings = boundary(at)
                submissions, decision_rows, rule_rows = [], [], []
                for species in ("Human", "Zombie"):
                    selected = [obs for obs in observations if obs["self_state"]["type"] == species]
                    actor = actors.get(species)
                    if actor is None:
                        for obs in selected:
                            aid = str(obs["self_state"]["id"])
                            assignment = obs["self_state"].get("model_assignment") or {}
                            model = opponents.get(species)
                            if model is None:
                                name = assignment.get("model_id", species + "DefaultModel")
                                parameters = assignment.get("parameters")
                                cache_key = (name, dumps(parameters))
                                if cache_key not in opponent_models:
                                    opponent_models[cache_key] = create_model(name, parameters)
                                model = opponent_models[cache_key]
                            before = deepcopy(memories.get(aid))
                            intent, memory, diagnostics = model.decide(obs, before, policy_rngs[aid])
                            intent = {**intent, "actor": aid}
                            memories[aid] = memory
                            submissions.append(intent)
                            rule_rows.append((obs, (intent, memory, diagnostics)))
                            store.record_policy(at, aid, controllers[aid]["key"], {"observation": obs, "memory_before": before,
                                "memory_after": memory, "intent": intent, "diagnostics": diagnostics, "policy": "frozen_opponent"})
                            action_counts[f"{species}:{intent['action']}"] += 1
                            duration = intent.get("parameters", {}).get("duration")
                            if duration is not None:
                                duration_counts[f"{species}:{intent['action']}:{duration}"] += 1
                            counters["all_decisions"] += 1
                        continue
                    chunk_size = max(1, min(settings.minibatch, settings.buffer_limit))
                    for offset in range(0, len(selected), chunk_size):
                        chunk = selected[offset:offset + chunk_size]
                        prepared = []
                        for obs in chunk:
                            aid = str(obs["self_state"]["id"])
                            memory = update_dated_memory(obs, memories.get(aid))
                            encoded = encoder.encode(obs, memory)
                            candidates = generator.generate(obs, memory, candidate_rngs[aid])
                            hidden = memory.get("hidden")
                            if hidden is None or len(hidden) != actor.hidden_size:
                                hidden = [0.] * actor.hidden_size
                            prepared.append((aid, memory, encoded, candidates, hidden))
                        local_batch = collate([item[2] for item in prepared], [item[3] for item in prepared], device=settings.device)
                        with torch.no_grad():
                            logits, hidden_out = actor(local_batch, torch.tensor([item[4] for item in prepared], dtype=torch.float32, device=settings.device))
                            log_probs = torch.log_softmax(logits.masked_fill(~local_batch["candidate_mask"].bool(), -torch.inf), -1)
                            local_values = None
                            if settings.algorithm == "ippo" and species in critics:
                                critic = critics[species]
                                critic_before = torch.stack([local_critic_hidden.get(item[0], torch.zeros(actor.hidden_size, device=settings.device)) for item in prepared])
                                local_values = critic(local_batch, critic_before)
                        for index, (aid, memory, encoded, candidates, hidden) in enumerate(prepared):
                            obs = chunk[index]
                            count = len(candidates.candidates)
                            old_logs = log_probs[index, :count].masked_fill(~local_batch["candidate_mask"][index, :count].bool(), -1e30).detach().cpu().tolist()
                            choice = _draw(old_logs, policy_rngs[aid])
                            intent = candidates.candidates[choice].intent.to_record()
                            intent["actor"] = aid
                            after_hidden = hidden_out[index].detach().cpu().tolist()
                            updated_memory = update_dated_memory(obs, memory, hidden=after_hidden, last_action=intent)
                            memories[aid] = updated_memory
                            if aid in pending:
                                store.end_decision(pending.pop(aid), at)
                            individual_value, team_value = 0., values.get(species, 0.)
                            critic_state = None
                            if local_values is not None:
                                individual_value = float(local_values["individual_value"].reshape(-1)[index])
                                team_value = float(local_values["team_value"].reshape(-1)[index])
                                critic_state = critic_before[index].detach().cpu().tolist()
                                local_critic_hidden[aid] = local_values["hidden"][index].detach()
                            elif species in critics:
                                with torch.no_grad():
                                    individual_value = float(critics[species].individual_value(embeddings[species], hidden_out[index:index + 1].detach()).reshape(-1)[0])
                            data = {"encoded": encoded.to_record(), "candidates": candidates.to_record(), "hidden": hidden,
                                    "hidden_after": after_hidden, "critic_hidden": critic_state, "choice": choice,
                                    "old_log_prob": old_logs[choice], "old_log_probs": old_logs,
                                    "intent": intent, "role": obs["self_state"].get("role"), "policy_version": versions[species]}
                            learning = training_species is None or species == training_species or training_species == "both"
                            row = None
                            if learning:
                                row = store.add_decision(controllers[aid]["key"], species, at, batch_id, data, individual_value, team_value)
                                pending[aid] = row
                                counters["learning_decisions"] += 1
                                role_counts[f"{species}:{obs['self_state'].get('role') or 'NONE'}"] += 1
                            store.record_policy(at, aid, controllers[aid]["key"], {"observation": obs, "memory_before": memory,
                                "memory_after": updated_memory, "intent": intent, "decision_row": row, "candidate_audit": candidates.audit})
                            for key, value in candidates.audit.items():
                                if isinstance(value, (int, float)):
                                    audit["candidate_" + key] += value
                            for key, value in encoded.audit.items():
                                if isinstance(value, (int, float)):
                                    audit["encoder_" + key] += value
                            action_counts[f"{species}:{intent['action']}"] += 1
                            duration = intent.get("parameters", {}).get("duration")
                            if duration is not None:
                                duration_counts[f"{species}:{intent['action']}:{duration}"] += 1
                            submissions.append(intent)
                            rule_rows.append((obs, (intent, behavior_models[species]._pack_memory(updated_memory), {"candidate_audit": candidates.audit,
                                "encoder_audit": encoded.audit, "policy_version": versions[species],
                                "chosen_index": choice, "old_log_probability": old_logs[choice]})))
                            decision_rows.append((aid, row))
                            counters["all_decisions"] += 1
                # The existing atomic rule records authentic dated observations and
                # private memory before admitting the common frozen batch. This is
                # essential for the engine's provenance checks on remembered reports.
                sim._run_rule("decision_batch", {"rows": rule_rows, "agents": [intent["actor"] for intent in submissions]})
                counters["frozen_batches"] += 1
                store.flush()
                if counters["frozen_batches"] % 32 == 0:
                    _disk_guard(directory, settings.min_free_bytes)
            before = (sim.time, sim.revision)
            if sim.next_event_time() <= sim.horizon:
                sim.step(timestamp=True, return_snapshot=False)
            else:
                sim.advance_until(sim.horizon, return_snapshot=False)
            if before == (sim.time, sim.revision):
                sim.advance_until(sim.horizon, return_snapshot=False)
            record_events()
            at = number(sim.time)
            store.population(at, sim.world_view["agents"])
            synchronize(at)
        at = number(sim.time)
        synchronize(at, terminal=True)
        record_events()
        # A final boundary is retained even when the last acting controller died.
        boundary(at)
        final_counts = store.population(at, sim.world_view["agents"])
        store.set_meta("end_time", at)
        store.set_meta("termination_reason", "HORIZON" if sim.time >= sim.horizon else "NO_LIVING_AGENTS")
        store.set_meta("status", "complete")
        metrics = {**dict(counters), "seed": seed, "n0": n0, "horizon": horizon, "simulated_seconds": at,
                   "final_counts": final_counts, "dead": n0 - final_counts["humans"] - final_counts["zombies"],
                   "role_decisions": dict(role_counts), "actions": dict(action_counts), "durations": dict(duration_counts),
                   "outcomes": dict(outcomes), "truncation": dict(audit), "policy_versions": versions,
                   "worker_pid": os.getpid(), "metadata": metadata or {}}
        metrics.setdefault("rejected_actions", 0)
        from .rewards import Objective
        neutral = Objective(alpha=settings.alpha, eta=settings.eta, q_human=0., q_zombie=0., beta=0., tau=settings.tau)
        for species, field in (("Human", "humans"), ("Zombie", "zombies")):
            integral = store.interval_population_reward(0., at, species, n0, horizon, neutral)
            metrics[species] = {"integrated_population_fraction": integral, "population_seconds": integral * n0 * horizon,
                                "final_population_fraction": final_counts[field] / n0,
                                "cohort_score": integral + settings.eta * final_counts[field] / n0}
            original = store.connection.execute("SELECT COUNT(*),SUM(end-start) FROM controllers WHERE species=? AND generation=0", (species,)).fetchone()
            metrics[species]["initial_controllers"] = original[0]
            metrics[species]["initial_individual_survival_seconds"] = original[1] or 0.
            metrics[species]["initial_survival_fraction"] = (original[1] or 0.) / (original[0] * horizon) if original[0] else None
        human, zombie = metrics["Human"], metrics["Zombie"]
        metrics["scores"] = {"C_H": human["cohort_score"], "C_Z": zombie["cohort_score"],
            "F_H": human["cohort_score"] - settings.q_human * zombie["cohort_score"],
            "F_Z": zombie["cohort_score"] - settings.q_zombie * human["cohort_score"],
            "human_integral": human["integrated_population_fraction"], "zombie_integral": zombie["integrated_population_fraction"],
            "human_terminal": settings.eta * human["final_population_fraction"], "zombie_terminal": settings.eta * zombie["final_population_fraction"],
            "final_humans": final_counts["humans"], "final_zombies": final_counts["zombies"], "N0": n0, "T": horizon}
        metrics["execution"] = execution.close()
        store.set_meta("metrics", metrics)
        store.flush()
        sim.checkpoint(str(directory / "final.runtime.json"))
    except BaseException as exc:
        try:
            store.set_meta("status", "incomplete")
            store.set_meta("error", {"type": type(exc).__name__, "message": str(exc)})
            store.flush()
        except Exception:
            pass
        raise
    finally:
        execution.close()
        if sim is not None:
            sim.close()
        store.close()
    metrics["wall_seconds"] = time.monotonic() - started
    metrics["cpu_seconds"] = time.process_time() - cpu_started
    metrics["retained_bytes"] = sum(path.stat().st_size for path in directory.rglob("*") if path.is_file())
    (directory / "episode.json").write_text(json.dumps(metrics, indent=2, allow_nan=False) + "\n")
    episode = EpisodeRollout(str(directory / "rollout.sqlite"), str(directory / "history.sqlite"), metrics)
    episode.pin(commit=True)
    return episode


def collect_worker(arguments):
    """Spawn-safe worker; each process owns one simulator and frozen network copy."""
    import torch
    from .config import MARLConfig
    arguments = dict(arguments)
    arguments["settings"] = MARLConfig.from_dict(arguments["settings"])
    from .execution import configure_execution, prepare_network
    device = configure_execution(arguments["settings"].device, arguments["settings"].cpu_threads)
    if "network_path" in arguments:
        from .networks import RecurrentActor, CentralizedCritic, LocalCritic
        payload = torch.load(arguments.pop("network_path"), map_location="cpu", weights_only=True)
        settings = arguments["settings"]
        critic_type = LocalCritic if settings.algorithm == "ippo" else CentralizedCritic
        arguments["actors"] = {species: RecurrentActor(species, settings.hidden_size) for species in payload["actors"]}
        arguments["critics"] = {species: critic_type(species, settings.hidden_size) for species in payload["critics"]}
        for key in ("actors", "critics"):
            for species, model in arguments[key].items():
                model.load_state_dict(payload[key][species])
                arguments[key][species] = prepare_network(model, device)
    return collect_episode(**arguments)


class CompleteWorldCollector:
    """Small object facade for framework backends and scripted experiments."""

    def __init__(self, actors, critics=None, settings=None):
        self.actors, self.critics, self.settings = actors, critics, settings

    def collect(self, scenario, output_dir, **options):
        return collect_episode(scenario, self.actors, self.critics, output_dir, settings=self.settings, **options)
