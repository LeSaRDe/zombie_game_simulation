"""Immutable, verified checkpoints at completed collection/update boundaries only."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import random
import shutil
import sys
import uuid


SCHEMA = "zombie-marl/completed-update-v1"


def checksum(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def source_pins():
    from zombie_sim.build_identity import current_build_digest
    root = Path(__file__).parent
    names = ("_io", "config", "rewards", "league", "experiments", "registration", "baselines", "candidates", "encoding", "networks", "model", "collector", "trajectories", "optimization", "trainer", "checkpoint", "execution")
    result = {name + ".py": checksum(root / (name + ".py")) for name in names}
    result["ontology"] = checksum(root.parent / "spec" / "zombie_game_ontology_v0.1.md")
    result["framework_build"] = current_build_digest()
    return result


def environment(device="cpu"):
    import numpy
    import torch
    result = {"python": platform.python_version(), "torch": str(torch.__version__), "numpy": str(numpy.__version__),
            "platform": sys.platform, "machine": platform.machine(),
            "deterministic_algorithms": torch.are_deterministic_algorithms_enabled(), "torch_threads": torch.get_num_threads()}
    if str(device).startswith("cuda"):
        properties = torch.cuda.get_device_properties(device)
        driver = Path("/proc/driver/nvidia/version")
        result["cuda_execution_v1"] = {"device": str(device), "name": properties.name,
            "capability": [properties.major, properties.minor], "total_memory": properties.total_memory,
            "runtime": torch.version.cuda, "cudnn": torch.backends.cudnn.version(),
            "driver": driver.read_text().splitlines()[0] if driver.exists() else None,
            "cublas_workspace": os.environ.get("CUBLAS_WORKSPACE_CONFIG"),
            "matmul_tf32": torch.backends.cuda.matmul.allow_tf32,
            "cudnn_tf32": torch.backends.cudnn.allow_tf32,
            "cudnn_deterministic": torch.backends.cudnn.deterministic,
            "cudnn_benchmark": torch.backends.cudnn.benchmark}
    return result


def capture_rng():
    import numpy as np
    import torch
    numpy_state = np.random.get_state()
    return {"python": random.getstate(), "numpy": [numpy_state[0], numpy_state[1].tolist(), *numpy_state[2:]],
            "torch": torch.get_rng_state(), "cuda": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else []}


def restore_rng(state):
    import numpy as np
    import torch
    random.setstate(state["python"])
    numpy_state = state["numpy"]
    np.random.set_state((numpy_state[0], np.asarray(numpy_state[1], dtype=np.uint32), *numpy_state[2:]))
    torch.set_rng_state(state["torch"].cpu())
    if state["cuda"]:
        if not torch.cuda.is_available():
            raise ValueError("This checkpoint requires its recorded CUDA RNG environment")
        torch.cuda.set_rng_state_all(state["cuda"])


def save_checkpoint(path, *, actors, critics, optimizers, state, settings, scenario, league=None):
    import torch
    path = Path(path).resolve()
    if path.exists():
        raise FileExistsError("Training checkpoints are immutable")
    if state.get("boundary", "completed_update") != "completed_update":
        raise ValueError("Only completed updates support exact training resume")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.parent / ("." + path.name + "." + uuid.uuid4().hex + ".tmp")
    temporary.mkdir()
    try:
        payload = {"schema": SCHEMA, "actors": {k: v.state_dict() for k, v in actors.items()},
                   "critics": {k: v.state_dict() for k, v in critics.items()},
                   "optimizers": {k: v.state_dict() for k, v in optimizers.items()}, "state": state,
                   "rng": capture_rng(), "league": league.state_dict() if league is not None else None}
        torch.save(payload, temporary / "training.pt")
        manifest = {"schema": SCHEMA, "resume_scope": "completed-update-only", "weights": "training.pt",
                    "sha256": checksum(temporary / "training.pt"), "sources": source_pins(), "environment": environment(settings.device if hasattr(settings, "device") else settings.get("device", "cpu")),
                    "settings": settings.to_dict() if hasattr(settings, "to_dict") else settings,
                    "scenario_sha256": fingerprint(scenario), "scenario": scenario,
                    "update": state.get("updates", 0), "decisions": state.get("decisions", 0),
                    "normalization": {"observations": "fixed documented scales", "values": "identity", "advantages": "mixed then per-species"}}
        (temporary / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
        for filename in ("training.pt", "manifest.json"):
            with (temporary / filename).open("rb") as stream:
                os.fsync(stream.fileno())
        temporary.rename(path)
        return {**manifest, "path": str(path)}
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise


def load_checkpoint(path, *, actors=None, critics=None, optimizers=None, expected_scenario=None, settings=None, league=None):
    import torch
    path = Path(path).resolve()
    if path.is_file() and path.name != "manifest.json":
        reference = json.loads(path.read_text())
        path = Path(reference["path"])
    elif path.is_file():
        path = path.parent
    manifest = json.loads((path / "manifest.json").read_text())
    if manifest.get("schema") != SCHEMA or manifest.get("resume_scope") != "completed-update-only":
        raise ValueError("Unsupported training checkpoint boundary/schema")
    if checksum(path / manifest["weights"]) != manifest["sha256"]:
        raise ValueError("Training checkpoint tensor checksum mismatch")
    if manifest["sources"] != source_pins():
        raise ValueError("Training checkpoint source/encoder/ontology dependency mismatch")
    execution_device = (settings.device if hasattr(settings, "device") else settings.get("device", "cpu")) if settings is not None else manifest["settings"].get("device", "cpu")
    if manifest["environment"] != environment(execution_device):
        raise ValueError("Exact training resume requires the recorded Python/ML/device environment")
    if expected_scenario is not None and fingerprint(expected_scenario) != manifest["scenario_sha256"]:
        raise ValueError("Training checkpoint scenario differs")
    if settings is not None:
        current = settings.to_dict() if hasattr(settings, "to_dict") else settings
        previous = manifest["settings"]
        # A larger total budget may be requested without changing subsequent updates.
        ignored = {"decisions", "min_free_bytes", "max_episodes"}
        if fingerprint({k: v for k, v in current.items() if k not in ignored}) != fingerprint({k: v for k, v in previous.items() if k not in ignored}):
            raise ValueError("Training checkpoint optimizer/sampler configuration differs")
    payload = torch.load(path / manifest["weights"], map_location="cpu", weights_only=True)
    if payload.get("schema") != SCHEMA:
        raise ValueError("Training checkpoint payload schema differs")
    for modules, key in ((actors, "actors"), (critics, "critics"), (optimizers, "optimizers")):
        if modules is not None:
            if set(modules) != set(payload[key]):
                raise ValueError(f"Checkpoint {key} member set differs")
            for name, module in modules.items():
                module.load_state_dict(payload[key][name])
    if league is not None and payload["league"] is not None:
        league.load_state_dict(payload["league"])
    restore_rng(payload["rng"])
    return {"state": payload["state"], "manifest": manifest, "path": str(path), "payload": payload}
