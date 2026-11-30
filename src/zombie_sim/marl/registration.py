"""Lazy process-local factories and a durable catalog of installed actor artifacts.

Catalog discovery imports no tensor library and loads no weights. Exact artifact
identity is verified when a model is used, including after worker startup.
"""
from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path

from ._io import canonical, digest, file_digest, read_json, write_json

_registered = {}


def _neutral_random(parameters=None):
    from .baselines import NeutralRandomModel
    return NeutralRandomModel(parameters)


def _neutral_utility(parameters=None):
    from .baselines import NeutralUtilityModel
    return NeutralUtilityModel(parameters)


def catalog_path():
    default = str((Path.cwd() / "training/task3/catalog.json").resolve())
    return Path(os.environ.setdefault("ZOMBIE_MARL_CATALOG", default))


@lru_cache(maxsize=32)
def _load(species, artifact, pin, parameters_json, model_id):
    import json
    try:
        from .model import HumanMARLModel, ZombieMARLModel
    except ImportError as error:
        raise ValueError("Recurrent MARL requires the learning extra in this Python environment") from error
    cls = HumanMARLModel if species == "Human" else ZombieMARLModel
    parameters = json.loads(parameters_json)
    if artifact:
        parameters["artifact"] = artifact
    model = cls(parameters)
    model.model_id = model_id
    return model


def _factory(species, model_id, artifact=None, pin=None):
    def create(parameters=None):
        parameters = dict(parameters or {})
        if artifact:
            if parameters.get("artifact", artifact) != artifact:
                raise ValueError("An installed model cannot replace its pinned artifact")
            if file_digest(Path(artifact) / "manifest.json") != pin:
                raise ValueError("Installed actor manifest changed; install a new immutable version")
        # Neural loading checks every file on first use; cache hits verify file pins
        # cheaply in the model's own artifact verifier at the decision boundary.
        model = _load(species, artifact, pin, canonical(parameters), model_id)
        model.verify_artifact()
        return model
    return create


def _register(model_id, species, label, version, description, artifact=None, pin=None, visible=True):
    from ..model_catalog import register_model
    identity = (species, artifact, pin, label, version, visible)
    replace = False
    if model_id in _registered:
        previous = _registered[model_id]
        if previous == identity:
            return
        # Switching study catalogs can relocate a byte-identical artifact. The
        # immutable ID binds its digest, not a process-global absolute path.
        # Still reject changed species, weights, version or picker metadata.
        if (not artifact or not isinstance(previous, tuple) or len(previous) != 6
                or (previous[0], *previous[2:]) != (identity[0], *identity[2:])
                or file_digest(Path(artifact) / "manifest.json") != pin):
            raise ValueError("An installed model identity cannot be rebound")
        replace = True
    register_model(model_id, _factory(species, model_id, artifact, pin), metadata={
        "model_id": model_id, "label": label, "version": version,
        "applicable_types": [species], "description": description} if visible else None, replace=replace)
    _registered[model_id] = identity


def _register_configured(entry):
    from ..model_catalog import register_model
    identity = ("configured", entry["base_model_id"], canonical(entry["parameters"]), entry["species"])
    name = entry["model_id"]
    if name in _registered:
        if _registered[name] != identity:
            raise ValueError("A configured behavior identity cannot be rebound")
        return
    def factory(parameters=None):
        from copy import copy
        from ..policies import create_model
        if parameters and parameters != entry["parameters"]:
            raise ValueError("A frozen behavior cannot override its parameters")
        # Registered MARL factories cache immutable weights. Alias the wrapper,
        # not that cache entry's identity; otherwise each subsequent collection
        # can accidentally configure the previous alias again.
        model = copy(create_model(entry["base_model_id"], entry["parameters"]))
        model.model_id = name
        return model
    register_model(name, factory)
    _registered[name] = identity


def bootstrap():
    from ..model_catalog import register_model
    for model_id, factory, label, description in (
            ("neutralRandom/v1", _neutral_random, "Random neutral candidates", "Uniform sampling from the neutral action proposal space."),
            ("neutralUtility/v1", _neutral_utility, "Utility on neutral candidates", "Explicit heuristic-assisted comparison on neutral proposals; separate from the learned actor.")):
        if model_id not in _registered:
            register_model(model_id, factory, metadata={"model_id": model_id, "label": label,
                "version": "1.0.0", "applicable_types": ["Human", "Zombie"], "description": description})
            _registered[model_id] = ("baseline",)
    for species in ("Human", "Zombie"):
        _register(f"marl{species}/v1", species, f"Recurrent {species.lower()} · untrained", "1.0.0",
                  "Randomly initialized local recurrent policy. Use for smoke checks; install a trained actor for experiments.")
    path = catalog_path()
    if path.exists():
        catalog = read_json(path)
        if catalog.get("schema") != "zombie-sim/installed-marl-v1":
            raise ValueError("Unsupported installed actor catalog schema")
        for entry in catalog["models"]:
            if entry.get("kind") == "configured":
                _register_configured(entry)
            else:
                _register(entry["model_id"], entry["species"], entry["label"], entry["version"],
                          entry["description"], entry["artifact"], entry["sha256"], entry.get("visible", True))


def install_artifact(artifact, label=None, *, visible=True):
    """Validate actor tensors, then register a digest-addressed local model choice."""
    import fcntl
    from .model import MARLModel
    artifact = Path(artifact).resolve()
    if not artifact.is_dir():
        raise ValueError("Choose an actor directory containing manifest.json and weights")
    model = MARLModel.load(artifact)
    manifest = read_json(artifact / "manifest.json")
    species = manifest["species"]
    pin = file_digest(artifact / "manifest.json")
    model_id = f"marl{species}/{pin[:20]}"
    status = manifest.get("training_status", "untrained")
    label = label or f"Recurrent {species.lower()} · {status} · {pin[:8]}"
    if not isinstance(label, str) or not label.strip() or len(label) > 160:
        raise ValueError("Model label must contain 1–160 characters")
    entry = {"model_id": model_id, "species": species, "label": label,
             "version": model.version, "artifact": str(artifact), "sha256": pin,
             "training_status": status, "visible": bool(visible),
             "description": f"Local recurrent actor ({status}). Artifact {pin[:12]}; per-agent private memory; local observations only."}
    path = catalog_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        catalog = read_json(path) if path.exists() else {"schema": "zombie-sim/installed-marl-v1", "models": []}
        previous = next((m for m in catalog["models"] if m["model_id"] == model_id), None)
        if previous and previous != entry:
            if not visible:
                entry = previous
            else:
                raise ValueError("This artifact is already installed under a different label or path")
        if not previous:
            catalog["models"].append(entry)
            write_json(path, catalog)
    bootstrap()
    return entry


def install_behavior_model(model, species):
    """Pin a configured baseline for complete training/evaluation history replay."""
    import fcntl
    parameters = getattr(model, "parameters", {})
    parameters = parameters.to_record() if hasattr(parameters, "to_record") else dict(parameters or {})
    base_id = model.model_id
    identity = {"base_model_id": base_id, "parameters": parameters, "species": species, "version": str(model.version)}
    entry = {**identity, "kind": "configured", "visible": False,
             "model_id": f"marlBehavior/{species}/{digest(identity)[:20]}"}
    path = catalog_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        catalog = read_json(path) if path.exists() else {"schema": "zombie-sim/installed-marl-v1", "models": []}
        previous = next((item for item in catalog["models"] if item["model_id"] == entry["model_id"]), None)
        if previous is not None and previous != entry:
            raise ValueError("Configured behavior identity collision")
        if previous is None:
            catalog["models"].append(entry)
            write_json(path, catalog)
    bootstrap()
    return entry
