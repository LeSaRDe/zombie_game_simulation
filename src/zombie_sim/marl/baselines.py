"""Explicit comparison arms over the neutral candidate space."""
from __future__ import annotations

import hashlib
from pathlib import Path

from ..entities import Decision
from ..modeling import ObjectDecisionModel
from .candidates import NeutralCandidateGenerator, record, number
from .encoding import update_dated_memory, apply_ablations, ENCODER_VERSION


class NeutralRandomModel(ObjectDecisionModel):
    model_id = "neutralRandom/v1"
    version = "1.0.0"

    def choose(self, observation, memory, rng):
        obs, memory = apply_ablations(observation, memory, self.parameters.get("ablations", {}))
        memory = update_dated_memory(obs, memory)
        candidates = NeutralCandidateGenerator(cap=int(self.parameters.get("candidate_limit", 128))).generate(obs, memory, rng)
        candidate = candidates[rng.randrange(len(candidates))]
        memory = update_dated_memory(obs, memory, last_action=candidate.intent)
        return Decision(candidate.intent, memory, {"arm": "neutral_random", "candidate_audit": candidates.audit})

    def manifest(self):
        manifest = super().manifest()
        root = Path(__file__).resolve().parents[1]
        names = ("marl/candidates.py", "marl/encoding.py", "domain.py", "geometry.py", "registry.py",
                 "domain_model/profiles.py", "domain_model/roles.py")
        manifest["dependencies"].extend({"module": "zombie_sim." + name[:-3].replace("/", "."),
                                         "sha256": hashlib.sha256((root / name).read_bytes()).hexdigest()} for name in names)
        manifest.update(encoder_version=ENCODER_VERSION, candidate_version=NeutralCandidateGenerator.version)
        return manifest


class NeutralUtilityModel(NeutralRandomModel):
    """A transparent heuristic comparison, never the principal learned arm.

    This is intentionally a new scored-neutral baseline, not a redefinition of
    the historical utility model or an imitation-learning source.
    """
    model_id = "neutralUtility/v1"

    def choose(self, observation, memory, rng):
        obs, memory = apply_ablations(observation, memory, self.parameters.get("ablations", {}))
        own = obs["self_state"]
        memory = update_dated_memory(obs, memory)
        candidates = NeutralCandidateGenerator(cap=int(self.parameters.get("candidate_limit", 128))).generate(obs, memory, rng)
        scores = []
        for candidate in candidates:
            action = candidate.intent.action
            score = 0.
            if action in {"melee", "claw", "bite", "power_strike", "spit"}:
                score = 2.
            elif action in {"treat_infection", "first_aid"}:
                score = 3.
            elif action in {"eat", "feed"}:
                score = 1. + (100 - number(own.get("life", 100))) / 100
            elif action == "rest":
                score = (100 - number(own.get("stamina", 100))) / 30
            elif action == "pickup":
                score = .5
            elif action == "move":
                score = .1
            scores.append(score)
        best = max(scores)
        selected = rng.choice([i for i, score in enumerate(scores) if score == best])
        memory = update_dated_memory(obs, memory, last_action=candidates[selected].intent)
        return Decision(candidates[selected].intent, memory,
                        {"arm": "heuristic_assisted_neutral", "score": best, "candidate_audit": candidates.audit})
