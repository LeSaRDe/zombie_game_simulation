"""Immutable opponent archive with explicit, reproducible episode sampling."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import random
import shutil

from ._io import digest, file_digest, read_json, write_json


def _tuples(value):
    return tuple(_tuples(x) for x in value) if isinstance(value, (list, tuple)) else value


class OpponentLeague:
    def __init__(self, directory, max_snapshots=12, seed=0):
        if isinstance(max_snapshots, bool) or not isinstance(max_snapshots, int) or max_snapshots < 2:
            raise ValueError("An opponent league requires at least two retained snapshots")
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.max_snapshots = max_snapshots
        self.rng = random.Random(seed)
        self.snapshots = {"Human": [], "Zombie": []}
        if (self.directory / "league.json").exists():
            self.load_state_dict(read_json(self.directory / "league.json"))

    def add(self, species, artifact, step, validation=None):
        if species not in self.snapshots or not isinstance(step, int) or step < 0:
            raise ValueError("Invalid league species or step")
        if validation is not None and validation.get("split", "validation") != "validation":
            raise ValueError("Archive selection may use validation outcomes only")
        source = Path(artifact).resolve()
        manifest = read_json(source / "manifest.json")
        if manifest.get("species") != species:
            raise ValueError("Opponent artifact species mismatch")
        pin = file_digest(source / "manifest.json")
        if any(item["sha256"] == pin for item in self.snapshots[species]):
            return next(deepcopy(item) for item in self.snapshots[species] if item["sha256"] == pin)
        files = {str(p.relative_to(source)): file_digest(p) for p in sorted(source.rglob("*")) if p.is_file()}
        if any(p.is_symlink() for p in source.rglob("*")):
            raise ValueError("Opponent snapshots may not contain symlinks")
        destination = self.directory / species.lower() / pin
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            actual = {str(p.relative_to(destination)): file_digest(p) for p in destination.rglob("*") if p.is_file()}
            if actual != files:
                raise ValueError("Existing immutable opponent snapshot has changed")
        else:
            shutil.copytree(source, destination)
        entry = {"artifact": str(destination), "sha256": pin, "files": files, "step": step,
                 "validation": deepcopy(validation), "kind": "historical"}
        self.snapshots[species].append(entry)
        # Keep latest and evenly spaced historical anchors. Files remain retained.
        values = sorted(self.snapshots[species], key=lambda x: (x["step"], x["sha256"]))
        if len(values) > self.max_snapshots:
            indices = {round(i * (len(values) - 1) / (self.max_snapshots - 1)) for i in range(self.max_snapshots)}
            values = [values[i] for i in sorted(indices)]
        self.snapshots[species] = values
        write_json(self.directory / "league.json", self.state_dict())
        return deepcopy(entry)

    def select(self, species, rng=None):
        if species not in self.snapshots:
            raise ValueError("Unknown opponent species")
        rng = rng or self.rng
        values = self.snapshots[species]
        draw = rng.random()
        # The latest means current frozen behavior, not necessarily an archived file.
        threshold = .5 if values else .8
        if draw < threshold:
            return {"kind": "latest", "artifact": None, "sha256": None}
        if draw >= .8:
            return {"kind": "utility", "artifact": None, "sha256": None}
        entry = deepcopy(values[rng.randrange(len(values))])
        for name, expected in entry["files"].items():
            if file_digest(Path(entry["artifact"]) / name) != expected:
                raise ValueError("Opponent snapshot checksum mismatch")
        return entry

    def state_dict(self):
        return {"schema": "zombie-sim/opponent-league-v1", "max_snapshots": self.max_snapshots,
                "snapshots": deepcopy(self.snapshots), "rng": self.rng.getstate()}

    def load_state_dict(self, state):
        if state.get("schema") != "zombie-sim/opponent-league-v1" or set(state["snapshots"]) != {"Human", "Zombie"}:
            raise ValueError("Incompatible opponent league")
        if state["max_snapshots"] != self.max_snapshots:
            raise ValueError("Opponent retention policy changed")
        for entries in state["snapshots"].values():
            for entry in entries:
                for name, expected in entry["files"].items():
                    if file_digest(Path(entry["artifact"]) / name) != expected:
                        raise ValueError("Opponent snapshot checksum mismatch")
        self.snapshots = deepcopy(state["snapshots"])
        self.rng.setstate(_tuples(state["rng"]))
