"""Two-species recurrent PPO training with immutable completed-update resume."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
import multiprocessing
import os
from pathlib import Path
import random
import time

from .config import MARLConfig
from .trajectories import stable_seed


def _atomic_json(path, value):
    path = Path(path)
    temporary = path.with_name("." + path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")
    os.replace(temporary, path)


def _scenario(value):
    if isinstance(value, (str, Path)):
        from zombie_sim.config_io import loads
        path = Path(value)
        return loads(path.read_text(), "toml" if path.suffix.lower() == ".toml" else "json")
    return deepcopy(value)


def _unused_directory(path):
    """Retain interrupted work while a completed-boundary resume redoes its update."""
    path = Path(path)
    if not path.exists():
        return path
    attempt = 1
    while path.with_name(f"{path.name}-attempt-{attempt:04d}").exists():
        attempt += 1
    return path.with_name(f"{path.name}-attempt-{attempt:04d}")


def _scenario_selection(base, settings, rng):
    sampler_metadata = {}
    if settings.scenarios:
        from .experiments import sample_curriculum
        selected, sampler_metadata = sample_curriculum(settings.scenarios, rng)
    else:
        selected = deepcopy(base)
    metadata = {key: selected.pop(key) for key in ("family", "stage", "split", "instance_id", "layout_id") if key in selected}
    metadata.update(sampler_metadata)
    if metadata.get("split", "train") != "train":
        raise ValueError("Only training instances may enter a PPO collection")
    metadata.setdefault("family", "configured")
    metadata.setdefault("stage", "explicit")
    metadata["split"] = "train"
    # Split manifests may wrap the ordinary simulator configuration.
    if isinstance(selected.get("scenario"), dict):
        selected = selected["scenario"]
    return selected, metadata


class Trainer:
    """Own two actors, two independent critics, four optimizers and seed streams."""

    def __init__(self, scenario, output, settings=None, *, resume=None):
        import numpy as np
        import torch
        from .networks import RecurrentActor, CentralizedCritic, LocalCritic
        from .league import OpponentLeague
        from .checkpoint import load_checkpoint
        from .execution import configure_execution, prepare_network

        self.settings = settings if isinstance(settings, MARLConfig) else MARLConfig.from_dict(settings or {})
        self.scenario = _scenario(scenario)
        if not isinstance(self.scenario, dict):
            raise TypeError("A scenario must be a configuration record or JSON/TOML path")
        self.output = Path(output).resolve()
        self.output.mkdir(parents=True, exist_ok=True)
        self.settings.device = configure_execution(self.settings.device, self.settings.cpu_threads)
        random.seed(stable_seed(self.settings.seed, "python"))
        np.random.seed(stable_seed(self.settings.seed, "numpy") % (2**32))
        torch.manual_seed(stable_seed(self.settings.seed, "network"))
        self.actors = {species: prepare_network(RecurrentActor(species, hidden_size=self.settings.hidden_size), self.settings.device) for species in ("Human", "Zombie")}
        critic_type = LocalCritic if self.settings.algorithm == "ippo" else CentralizedCritic
        self.critics = {species: prepare_network(critic_type(species, hidden_size=self.settings.hidden_size), self.settings.device) for species in ("Human", "Zombie")}
        self.optimizers = {}
        for species in self.actors:
            self.optimizers[species + "_actor"] = torch.optim.Adam(self.actors[species].parameters(), lr=self.settings.learning_rate)
            self.optimizers[species + "_critic"] = torch.optim.Adam(self.critics[species].parameters(), lr=self.settings.learning_rate)
        self.sampler_rng = random.Random(stable_seed(self.settings.seed, "scenario_sampler"))
        self.minibatch_rng = random.Random(stable_seed(self.settings.seed, "minibatch"))
        self.league = OpponentLeague(self.output / "league", seed=stable_seed(self.settings.seed, "opponent_league"))
        self.state = {"boundary": "completed_update", "updates": 0, "decisions": 0, "episodes": 0,
                      "simulated_seconds": 0., "all_decisions": 0, "next_species": "Human", "updates_log": [],
                      "sampler_rng": self.sampler_rng.getstate(), "minibatch_rng": self.minibatch_rng.getstate(),
                      "curriculum": {"mode": "explicit_fixed_distribution", "promotions": []},
                      "normalization": {"observation": "fixed", "values": "identity"}, "artifacts": {}}
        self.last_checkpoint = None
        if resume:
            loaded = load_checkpoint(resume, actors=self.actors, critics=self.critics, optimizers=self.optimizers,
                                     expected_scenario=self.scenario, settings=self.settings, league=self.league)
            self.state = loaded["state"]
            self.sampler_rng.setstate(self.state["sampler_rng"])
            self.minibatch_rng.setstate(self.state["minibatch_rng"])
            self.last_checkpoint = loaded["path"]
        elif (self.output / "latest_checkpoint.json").exists():
            raise FileExistsError("A training run already exists; pass resume or choose a fresh output directory")
        _atomic_json(self.output / "run.json", {"schema": "zombie-marl/training-run-v1", "scenario": self.scenario,
                     "settings": self.settings.to_dict(), "resume": str(resume) if resume else None,
                     "resume_scope": "completed-update-only", "initialization": "random; no utility imitation",
                     "environment_workers": self.settings.env_workers, "return_estimator": self.settings.estimator,
                     "comparison_note": "Strict MAPPO/IPPO comparisons require estimator=mc for both arms"})

    def _episode_arguments(self, species, index):
        from .model import MARLModel
        scenario, metadata = _scenario_selection(self.scenario, self.settings, self.sampler_rng)
        base_seed = self.settings.train_seeds[index % len(self.settings.train_seeds)]
        seed = stable_seed(self.settings.seed, "train_scenario", base_seed, index)
        opposing = "Zombie" if species == "Human" else "Human"
        opponent = self.league.select(opposing)
        actors = {species: self.actors[species]}
        if opponent["kind"] == "latest":
            actors[opposing] = self.actors[opposing]
        elif opponent["kind"] == "historical":
            actors[opposing] = MARLModel.load(opponent["artifact"]).actor.to(self.settings.device)
        metadata.update(opponent=opponent, episode_index=index,
                        behavior_directory=str(self.output / "behavior"),
                        behavior_status={kind: "trained" if any(item["species"] == kind for item in self.state["updates_log"]) else "untrained" for kind in ("Human", "Zombie")},
                        policy_versions={species: f"update-{self.state['updates']}", opposing:
                            opponent.get("sha256") or (f"update-{self.state['updates']}" if opponent["kind"] == "latest" else "utility")},
                        seed_streams={"scenario": seed,
                        "simulator": seed, "policy": "SHA256(seed,policy,identity,generation)",
                        "candidate": "SHA256(seed,candidate,identity,generation)",
                        "worker_assignment": index % self.settings.env_workers})
        return {"scenario": scenario, "actors": actors, "critics": self.critics,
                "output_dir": str(_unused_directory(self.output / "episodes" / f"episode-{index:08d}")), "seed": seed,
                "settings": self.settings, "training_species": species, "policy_version": self.state["updates"], "metadata": metadata}

    def _collect(self, species, target):
        from .collector import collect_episode, collect_worker
        episodes, collected = [], 0
        pool = None
        try:
            if self.settings.env_workers > 1:
                pool = ProcessPoolExecutor(max_workers=self.settings.env_workers, mp_context=multiprocessing.get_context("spawn"))
            while collected < target:
                available = self.settings.max_episodes - self.state["episodes"]
                if available <= 0:
                    raise RuntimeError("The declared maximum episode budget was reached before completing this update")
                count = min(self.settings.env_workers, available)
                tasks = [self._episode_arguments(species, self.state["episodes"] + offset) for offset in range(count)]
                # All launched worlds drain under the same immutable behavior weights.
                if pool:
                    import torch
                    portable = []
                    for task in tasks:
                        directory = Path(task["output_dir"])
                        directory.mkdir(parents=True, exist_ok=True)
                        network_path = directory / "frozen_collection.pt"
                        torch.save({key: {name: {k: v.detach().cpu() for k, v in model.state_dict().items()} for name, model in task[key].items()}
                                    for key in ("actors", "critics")}, network_path)
                        portable.append({**{key: value for key, value in task.items() if key not in {"actors", "critics", "settings"}},
                                         "settings": self.settings.to_dict(), "network_path": str(network_path)})
                    wave = list(pool.map(collect_worker, portable))
                else:
                    wave = [collect_episode(**tasks[0])]
                for episode in wave:
                    episodes.append(episode)
                    collected += episode.metrics.get("learning_decisions", 0)
                    self.state["episodes"] += 1
                    self.state["all_decisions"] += episode.metrics.get("all_decisions", 0)
                    self.state["simulated_seconds"] += episode.metrics["simulated_seconds"]
                if len(episodes) >= 8 and not collected:
                    raise RuntimeError(f"Training distribution produced no living {species} decisions in eight complete worlds")
            return episodes, collected
        finally:
            if pool:
                pool.shutdown(wait=True, cancel_futures=True)

    def _publish(self):
        from .checkpoint import save_checkpoint
        from .model import MARLModel
        update = self.state["updates"]
        artifact_directory = _unused_directory(self.output / "actors" / f"update-{update:06d}")
        for species, actor in self.actors.items():
            destination = artifact_directory / species.lower()
            model = MARLModel({"candidate_limit": self.settings.candidate_limit}, species=species, actor=actor)
            trained = any(item["species"] == species for item in self.state["updates_log"])
            model.save(destination, training_status="trained" if trained else "untrained", metadata={
                "algorithm": self.settings.algorithm, "return_estimator": self.settings.estimator,
                "completed_updates": self.state["updates"], "learning_decisions": self.state["decisions"],
                "species_updated": trained, "objective": self.settings.objective.to_dict()})
            self.state["artifacts"][species] = str(destination)
            if self.state["updates_log"][-1]["species"] == species:
                self.league.add(species, destination, self.state["decisions"])
        self.state["sampler_rng"] = self.sampler_rng.getstate()
        self.state["minibatch_rng"] = self.minibatch_rng.getstate()
        checkpoint = save_checkpoint(_unused_directory(self.output / "checkpoints" / f"update-{update:06d}"), actors=self.actors,
            critics=self.critics, optimizers=self.optimizers, state=self.state, settings=self.settings, scenario=self.scenario, league=self.league)
        self.last_checkpoint = checkpoint["path"]
        _atomic_json(self.output / "latest_checkpoint.json", {"path": self.last_checkpoint, "update": update,
                     "decisions": self.state["decisions"], "sha256": checkpoint["sha256"]})

    def train(self):
        from .optimization import recurrent_ppo_update
        started = time.monotonic()
        start_decisions=self.state['decisions'];start_simulated=self.state['simulated_seconds']
        start_bytes=sum(path.stat().st_size for path in self.output.rglob('*') if path.is_file())
        while self.state["decisions"] < self.settings.decisions:
            species = self.state["next_species"] if self.settings.species == "both" else self.settings.species
            target = min(self.settings.rollout, self.settings.decisions - self.state["decisions"])
            collection_started = time.monotonic()
            episodes, count = self._collect(species, target)
            collection_seconds = time.monotonic() - collection_started
            optimization_started = time.monotonic()
            from .execution import ExecutionProbe
            with ExecutionProbe(self.settings.device, self.output / "updates" / f"update-{self.state['updates'] + 1:06d}", "optimization") as execution:
                execution.register("actor/" + species, self.actors[species])
                execution.register("critic/" + species, self.critics[species])
                diagnostics = recurrent_ppo_update(self.actors, self.critics, self.optimizers, episodes, self.settings, species,
                                                   self.minibatch_rng, policy_version=f"update-{self.state['updates']}", execution=execution)
            diagnostics["execution"] = execution.result
            self.state["decisions"] += count
            self.state["updates"] += 1
            self.state["next_species"] = "Zombie" if species == "Human" else "Human"
            diagnostics.update(update=self.state["updates"], target_decisions=target, actual_decisions=count,
                               overshoot=count - target, collection_seconds=collection_seconds,
                               optimization_seconds=time.monotonic() - optimization_started,
                               episodes=[episode.to_record() for episode in episodes])
            self.state["updates_log"].append(diagnostics)
            self._publish()
            _atomic_json(self.output / "metrics.json", self.result(time.monotonic() - started))
        result = self.result(time.monotonic() - started)
        from .resources import throughput
        measured_decisions=self.state['decisions']-start_decisions
        if measured_decisions:
            result['throughput']=throughput(learning_decisions=measured_decisions,wall_seconds=result['wall_seconds_this_invocation'],
                simulated_seconds=self.state['simulated_seconds']-start_simulated,retained_bytes=max(0,result['retained_bytes']-start_bytes))
        _atomic_json(self.output / "metrics.json", result)
        return result

    def result(self, elapsed=0.):
        return {"schema": "zombie-marl/training-result-v1", "algorithm": self.settings.algorithm,
                "budget_unit": "total learning-faction action decisions across alternating species updates",
                "decisions_by_species": {species: sum(item["actual_decisions"] for item in self.state["updates_log"] if item["species"] == species) for species in ("Human", "Zombie")},
                "return_estimator": self.settings.estimator, "objective": self.settings.objective.to_dict(),
                "requested_decisions": self.settings.decisions, "actual_decisions": self.state["decisions"],
                "overshoot": max(0, self.state["decisions"] - self.settings.decisions), "updates": self.state["updates"],
                "world_episodes": self.state["episodes"], "all_decisions": self.state["all_decisions"],
                "simulated_seconds": self.state["simulated_seconds"], "wall_seconds_this_invocation": elapsed,
                "retained_bytes": sum(path.stat().st_size for path in self.output.rglob("*") if path.is_file()),
                "artifacts": deepcopy(self.state["artifacts"]), "checkpoint": self.last_checkpoint,
                "updates_log": deepcopy(self.state["updates_log"]), "resume_scope": "completed-update-only",
                "scientific_claim": "Optimization and validation must be assessed separately; training return alone is not evidence of emergence"}


def train(config, output, settings=None, resume=None):
    """Public backend entry point; legacy training modules are untouched."""
    return Trainer(config, output, settings, resume=resume).train()


train_decision_models = train
