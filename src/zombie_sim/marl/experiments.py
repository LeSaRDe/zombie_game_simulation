"""Disjoint task preparation and validation-only experiment decisions."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import random
import math

from ._io import digest, file_digest, read_json, write_json

FAMILIES = ("open", "scarce", "infection", "barriers")


def curriculum_group(draw):
    """Frozen post-tutorial mixture; callers supply their checkpointed RNG draw."""
    if isinstance(draw, bool) or not isinstance(draw, (float, int)) or not math.isfinite(draw) or not 0 <= draw < 1:
        raise ValueError("A curriculum draw must lie in [0,1)")
    return "current" if draw < .5 else "prior" if draw < .75 else "randomized"


def sample_curriculum(scenarios, rng):
    """Sample a declared curriculum without promoting from training outcomes.

    The highest explicitly supplied numeric stage is current. Mixed draws choose
    among all supplied families/stages; the trainer supplies a fresh world seed.
    With no previous stage, the introductory distribution is current-only.
    """
    if not scenarios or any(not isinstance(s, dict) or s.get("split", "train") != "train" for s in scenarios):
        raise ValueError("Curriculum sampling requires declared training scenarios")
    stages = [s.get("stage", 0) for s in scenarios]
    if any(isinstance(s, bool) or not isinstance(s, int) or s < 0 for s in stages):
        raise ValueError("Curriculum stage labels must be nonnegative integers")
    stage = max(stages)
    current = [s for s in scenarios if s.get("stage", 0) == stage]
    prior = [s for s in scenarios if s.get("stage", 0) < stage]
    if prior:
        group = curriculum_group(rng.random())
        pools = {"current": current, "prior": prior, "randomized": scenarios}
        mixture = {"current": .5, "prior": .25, "randomized": .25}
    else:
        group, pools = "current", {"current": current}
        mixture = {"current": 1., "prior": 0., "randomized": 0.}
    return deepcopy(rng.choice(pools[group])), {"curriculum_group": group, "curriculum_mixture": mixture,
                                               "declared_current_stage": stage}


def layout_identity(scenario):
    from ..config import ConfigurationService
    semantic = ConfigurationService().semantic_config(scenario)
    for key in ("seed", "scenario", "human_model", "zombie_model", "family", "stage", "split", "instance_id"):
        semantic.pop(key, None)
    return digest(semantic)


def _scenario(family, stage, index, layout_seed, scenario_seed):
    rng = random.Random(layout_seed)
    count, horizon, size = ((6, 30, 70), (16, 120, 120), (32, 600, 180), (128, 1800, 320))[stage]
    humans, zombies = count * 2 // 3, count - count * 2 // 3
    length, width = size + rng.uniform(0, 15), size + rng.uniform(0, 15)
    amount = 2 if family == "scarce" else count
    roles_h = dict(zip(("DOCTOR", "WARRIOR", "SCOUT", "ENGINEER"), [humans // 4] * 4))
    roles_z = dict(zip(("TYRANT", "RUNNER", "SPITTER", "SCREAMER"), [zombies // 4] * 4))
    scenario = {"scenario": f"task3_{family}_stage{stage}_{index}", "seed": scenario_seed,
                "horizon": horizon, "incubation_duration": min(60, horizon * .5) if stage < 2 else 300,
                "world": {"length": length, "width": width},
                "population": {"humans": humans, "zombies": zombies,
                               "infected": 1 if family == "infection" else 0,
                               "human_roles": roles_h, "zombie_roles": roles_z},
                "stockpiles": [{"id": "supplies", "x": length * .25, "y": width * .5,
                                 "inventory": {"FOOD": amount, "MEDICAL_SUPPLY": amount, "MATERIAL": amount}}],
                "placement": {"sampler": "exact", "max_attempts": 10000},
                "barriers": []}
    if family == "barriers":
        scenario["barriers"] = [{"id": "wall_a", "type": "Obstacle", "footprint": [length * .5, 0, length * .5 + 1, width * .4]},
                                {"id": "wall_b", "type": "Obstacle", "footprint": [length * .5, width * .6, length * .5 + 1, width]}]
    from ..config import resolve_config
    return resolve_config(scenario)


def prepare_splits(output, stage=0, train_count=10, validation_count=20, test_count=30):
    """Write separate partition files; training loads only the train partition."""
    if stage not in range(4) or any(isinstance(n, bool) or not isinstance(n, int) or n < 1 for n in (train_count, validation_count, test_count)):
        raise ValueError("Stage must be 0–3 and partition counts positive")
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"schema": "zombie-sim/task-splits-v1", "stage": stage, "partitions": {}}
    seen = set()
    for split_index, (split, count) in enumerate(zip(("train", "validation", "test"), (train_count, validation_count, test_count))):
        records = []
        for family_index, family in enumerate(FAMILIES):
            for index in range(count):
                seed = (split_index + 1) * 1000000 + family_index * 10000 + index
                scenario = _scenario(family, stage, index, seed + 7000000, seed)
                identity = layout_identity(scenario)
                if identity in seen:
                    raise ValueError("Task generation produced overlapping layouts")
                seen.add(identity)
                records.append({"instance_id": identity, "family": family, "stage": stage,
                                "split": split, "scenario": scenario})
        target = output / f"{split}.json"
        write_json(target, records, exclusive=True)
        manifest["partitions"][split] = {"file": target.name, "sha256": file_digest(target),
                                          "count": len(records), "ids": [r["instance_id"] for r in records],
                                          "seeds": [r["scenario"]["seed"] for r in records]}
    write_json(output / "manifest.json", manifest, exclusive=True)
    return manifest


class ScenarioSplits:
    def __init__(self, path):
        self.access_trace = []
        self.path = Path(path).resolve()
        self.manifest = read_json(self.path)
        if self.manifest.get("schema") != "zombie-sim/task-splits-v1" or set(self.manifest["partitions"]) != {"train", "validation", "test"}:
            raise ValueError("Invalid scenario split manifest")
        seen_ids, seen_seeds = set(), set()
        for partition in self.manifest["partitions"].values():
            ids, seeds = set(partition["ids"]), set(partition["seeds"])
            if ids & seen_ids or seeds & seen_seeds or len(ids) != partition["count"] or len(seeds) != partition["count"]:
                raise ValueError("Scenario identities and seeds must be distinct across partitions")
            seen_ids |= ids
            seen_seeds |= seeds
        self.sha256 = file_digest(self.path)

    def load(self, split, selection=None, *, purpose=None):
        purpose = purpose or ("training" if split == "train" else "evaluation")
        entry = {"split": split, "purpose": purpose, "accepted": False, "status": "rejected"}
        self.access_trace.append(entry)
        permissions = {"training": {"train"}, "normalization": {"train"}, "tuning": {"train", "validation"},
                       "selection": {"validation"}, "validation": {"validation"}, "profiling": {"train"},
                       "evaluation": {"train", "validation", "test"}}
        # This gate precedes selection or partition reads, including rejected
        # requests carrying an otherwise valid selection receipt.
        if purpose not in permissions or split not in permissions[purpose]:
            entry["reason"] = "Purpose is not permitted to access this partition"
            raise ValueError(entry["reason"])
        try:
            records = self._load_authorized(split, selection)
        except Exception as error:
            entry["reason"] = str(error)
            raise
        entry.update(accepted=True, status="accepted", count=len(records))
        return records

    def _load_authorized(self, split, selection=None):
        if split not in ("train", "validation", "test"):
            raise ValueError("Unknown split")
        if split == "test":
            if selection is None:
                raise ValueError("Sealed tests require an immutable validation selection")
            selection = read_json(selection) if isinstance(selection, (str, Path)) else selection
            from .tuning import verify_selection
            verify_selection(selection)
            body = {k: v for k, v in selection.items() if k != "sha256"}
            if selection.get("sha256") != digest(body) or selection.get("split_manifest_sha256") != self.sha256 or selection.get("selection_split") != "validation":
                raise ValueError("Sealed selection checksum or split identity mismatch")
        partition = self.manifest["partitions"][split]
        path = self.path.parent / partition["file"]
        if path.resolve().parent != self.path.parent or file_digest(path) != partition["sha256"]:
            raise ValueError("Split path or checksum mismatch")
        records = read_json(path)
        if [r["instance_id"] for r in records] != partition["ids"] or [r["scenario"]["seed"] for r in records] != partition["seeds"]:
            raise ValueError("Split metadata does not match instances")
        if any(r["split"] != split or layout_identity(r["scenario"]) != r["instance_id"] for r in records):
            raise ValueError("Scenario layout identity mismatch")
        return records


def curriculum_promotion(current, candidate, *, minimum_improvement=0., tolerance=.05, required_actions=(), required_roles=()):
    """Promotion is an explicit validation decision, never a training-return trigger."""
    if any(r.get("split") != "validation" for r in (current, candidate)):
        raise ValueError("Curriculum promotion requires validation evidence")
    reasons = []
    if candidate["score"] < current["score"] + minimum_improvement:
        reasons.append("current-stage improvement threshold not met")
    for family, score in current.get("retained", {}).items():
        if candidate.get("retained", {}).get(family, float("-inf")) < score - tolerance:
            reasons.append(f"retained family regressed: {family}")
    for key, required in (("actions", required_actions), ("roles", required_roles)):
        missing = set(required) - set(candidate.get(key, []))
        if missing:
            reasons.append(f"missing {key} exposure: {sorted(missing)}")
    return {"promote": not reasons, "reasons": reasons, "source_split": "validation"}

