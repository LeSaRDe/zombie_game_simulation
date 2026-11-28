"""Run-neutral preparation and bounded, workspace-owned initialization inputs.

Preparation executes the ordinary initializer without creating a simulation.
Only server-generated artifacts cross the later admission boundary; the GUI
receives opaque identities rather than authority to submit an initialized world.
"""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import threading
import time
from typing import Protocol
import uuid

from .config import ConfigError, ConfigurationService
from .build_identity import LOADED_BUILD_DIGEST, current_build_digest


SCHEMA = "zombie-sim/prepared-initialization-v1"
PROVIDER = "zombie_sim.config.ConfigurationService:v1"
_TOKEN = re.compile(r"[0-9a-f]{32}\Z")


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _build_digest():
    return current_build_digest()


# An already-running service must not certify old loaded code under new files.
_LOADED_BUILD = LOADED_BUILD_DIGEST


class PreparationError(ConfigError):
    """A preparation that cannot safely be reused or admitted."""
    path = "prepared_artifact_id"

    def __init__(self, message, *, code="PREPARATION_INVALID"):
        super().__init__(message)
        self.code = code
        self.recoverable = code in {"PREPARATION_UNAVAILABLE", "PREPARATION_EXPIRED", "PREPARATION_STALE"}


def _bindings():
    from .registry import DEFAULT_CATALOG, source_hashes
    current = _build_digest()
    if current != _LOADED_BUILD:
        raise PreparationError("Simulation source files changed while the service was running. Restart the service and prepare again.", code="PREPARATION_STALE")
    sources = source_hashes()
    if sources != DEFAULT_CATALOG.loaded_source_hashes:
        raise PreparationError("Ontology or provenance files changed while the service was running. Restart the service and prepare again.", code="PREPARATION_STALE")
    return {"provider": PROVIDER, "build_sha256": current, "sources": sources}


def _atomic_write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".partial")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            stream.write(_json(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        descriptor = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    finally:
        temporary.unlink(missing_ok=True)


def _cancelled(event):
    if event is not None and event.is_set():
        from .application import ViewCancelled
        raise ViewCancelled("Initialization preparation was cancelled before admission")


@dataclass(frozen=True)
class PlacementDiagnostics:
    """Detached, typed envelope for successful or exhausted placement counters."""
    serialized: str

    @classmethod
    def create(cls, config, *, outcome, counters=None):
        placement = config["placement"]
        population = config["population"]
        record = {"outcome": outcome, "sampler": placement["sampler"],
                  "seed": config["seed"], "population": deepcopy(population),
                  "agent_count": population["humans"] + population["zombies"],
                  "world": deepcopy(config["world"]),
                  "minimum_separation": placement["minimum_separation"],
                  "cross_type_separation": placement["cross_type_separation"],
                  "max_attempts": placement["max_attempts"],
                  "max_point_attempts": placement["max_point_attempts"],
                  "constraints_relaxed": False, "fallback_occurred": False,
                  "infeasibility_proven": False, **deepcopy(counters or {})}
        return cls(_json(record))

    def to_record(self):
        return json.loads(self.serialized)


class InitializationStateCodec:
    """Preserve all mapping insertion order inside the checksummed payload.

    Canonical JSON may sort envelope keys, but ordering-bearing state mappings
    are represented by entry arrays. Reordering agents or another collection
    therefore changes the checksum instead of silently changing startup order.
    """
    schema = "zombie-sim/initialization-state-v1"

    @classmethod
    def encode(cls, state):
        from .runtime import _encode
        def ordered(value):
            if isinstance(value, dict):
                return {"$prepared_type": "mapping", "items": [[key, ordered(child)] for key, child in value.items()]}
            if isinstance(value, list):
                return [ordered(child) for child in value]
            return value
        return {"codec": cls.schema, "value": ordered(_encode(state))}

    @classmethod
    def decode(cls, record):
        from .runtime import _decode
        if not isinstance(record, dict) or set(record) != {"codec", "value"} or record["codec"] != cls.schema:
            raise ValueError("Unsupported ordered initialization state codec")
        def unordered(value):
            if isinstance(value, list):
                return [unordered(child) for child in value]
            if not isinstance(value, dict):
                return value
            if set(value) != {"$prepared_type", "items"} or value["$prepared_type"] != "mapping" or not isinstance(value["items"], list):
                raise ValueError("Malformed ordered initialization mapping")
            result = {}
            for entry in value["items"]:
                if not isinstance(entry, list) or len(entry) != 2 or not isinstance(entry[0], str) or entry[0] in result:
                    raise ValueError("Malformed or duplicate initialization mapping key")
                result[entry[0]] = unordered(entry[1])
            return result
        return _decode(unordered(record["value"]))


@dataclass(frozen=True)
class PreparationResult:
    """A successful initialized world, without a simulation or workspace identity."""
    serialized: str

    @classmethod
    def create(cls, resolved, state, bindings):
        sampling = state.get("initialization", {})
        agents = list(state["agents"].values())
        population = {"humans": 0, "zombies": 0, "infected": 0, "human_roles": {}, "zombie_roles": {}}
        for agent in agents:
            human = agent["type"] == "Human"
            population["humans" if human else "zombies"] += 1
            if human and agent.get("infection_episode"):
                population["infected"] += 1
            if agent.get("role"):
                roles = population["human_roles" if human else "zombie_roles"]
                roles[agent["role"]] = roles.get(agent["role"], 0) + 1
        diagnostics = PlacementDiagnostics.create(resolved, outcome="ready", counters={
            "population": population, "agent_count": len(agents),
            "sampler_version": sampling.get("sampler"),
            **{key: deepcopy(sampling[key]) for key in ("attempts", "proposals", "approximate", "burn_in", "accepted_relocations") if key in sampling},
            "initialization": deepcopy(sampling)}).to_record()
        return cls(_json({"resolved": resolved, "state": InitializationStateCodec.encode(state),
                          "diagnostics": diagnostics, "bindings": bindings}))

    @classmethod
    def from_record(cls, record):
        return cls(_json(record))

    def to_record(self):
        return json.loads(self.serialized)

    @property
    def resolved(self):
        resolved = self.to_record()["resolved"]
        order = ConfigurationService().legacy_role_order(resolved)
        if order is not None:
            for key, names in order.items():
                resolved["population"][key] = {name: resolved["population"][key][name] for name in names}
        return resolved

    @property
    def state(self):
        return InitializationStateCodec.decode(self.to_record()["state"])

    @property
    def diagnostics(self):
        return self.to_record()["diagnostics"]


class InitializationPreparationService:
    """Own ordinary initialization; isolated workers return immutable results."""
    def __init__(self, configuration=None):
        self.configuration = configuration if configuration is not None else ConfigurationService()

    def assert_supported(self):
        from .config import DEFAULTS, _BUILTIN_INITIALIZATION_METHODS, make_agent, baseline_graph, provenance
        service = self.configuration
        if (type(service) is not ConfigurationService or service.defaults != DEFAULTS
                or service.agent_factory is not make_agent or service.graph_provider is not baseline_graph
                or service.provenance_provider is not provenance
                or any(name in vars(service) or getattr(type(service), name) is not implementation
                       for name, implementation in _BUILTIN_INITIALIZATION_METHODS.items())):
            raise PreparationError("This custom configuration initializer does not support prepared creation. Use its direct initialization path or provide a compatible preparation integration.", code="PREPARATION_UNSUPPORTED")
        return _bindings()

    def prepare(self, config):
        before = self.assert_supported()
        resolved = self.configuration.resolve(config)
        state = self.configuration.initialize(resolved)
        after = self.assert_supported()
        if before != after:
            raise PreparationError("Initialization sources changed during preparation. Prepare again with a stable service build.", code="PREPARATION_STALE")
        if "run_id" in state:
            raise PreparationError("Prepared initialization must not own a simulation run identity")
        return PreparationResult.create(resolved, state, after)


@dataclass(frozen=True)
class PreparedInitialization:
    """Immutable verified input; reading it never reruns the sampler."""
    serialized: str

    @classmethod
    def from_record(cls, record, *, root, config=None):
        try:
            record = deepcopy(record)
            checksum = record.pop("checksum")
            if _digest(record) != checksum:
                raise PreparationError("Prepared initialization checksum mismatch")
            if record["schema"] != SCHEMA or not _TOKEN.fullmatch(record["artifact_id"]):
                raise PreparationError("Unsupported prepared initialization artifact")
            if record["workspace"] != str(Path(root).resolve()):
                raise PreparationError("Prepared initialization belongs to a different workspace")
            result = record["result"]
            if result["bindings"] != _bindings():
                raise PreparationError("Prepared initialization uses different source or build bindings. Prepare again.", code="PREPARATION_STALE")
            if record["config_sha256"] != _digest(result["resolved"]):
                raise PreparationError("Prepared initialization configuration checksum mismatch")
            if config is not None:
                resolved = ConfigurationService().resolve(config)
                if _digest(resolved) != record["config_sha256"]:
                    raise PreparationError("Prepared initialization does not match the complete configuration and seed. Prepare again.", code="PREPARATION_STALE")
            state = PreparationResult.from_record(result).state
            if ("run_id" in state or state.get("scenario_fingerprint") != result["resolved"]["fingerprint"]
                    or state.get("source_provenance") != result["resolved"]["provenance"]):
                raise PreparationError("Prepared initialization identity/provenance mismatch")
            record["checksum"] = checksum
            return cls(_json(record))
        except (KeyError, TypeError, ValueError) as error:
            if isinstance(error, PreparationError):
                raise
            raise PreparationError("Malformed prepared initialization artifact") from error

    @classmethod
    def read(cls, path, *, root, config=None):
        try:
            path = Path(path)
            if path.is_symlink():
                raise PreparationError("Prepared initialization must be an owned regular file")
            return cls.from_record(json.loads(path.read_text()), root=root, config=config)
        except (OSError, json.JSONDecodeError) as error:
            raise PreparationError("Prepared initialization input is missing or unreadable", code="PREPARATION_UNAVAILABLE") from error

    def to_record(self):
        return json.loads(self.serialized)

    @property
    def artifact_id(self):
        return self.to_record()["artifact_id"]

    @property
    def resolved(self):
        return PreparationResult.from_record(self.to_record()["result"]).resolved

    @property
    def state(self):
        return PreparationResult.from_record(self.to_record()["result"]).state

    @property
    def diagnostics(self):
        return self.to_record()["result"]["diagnostics"]

    @property
    def audit(self):
        record = self.to_record()
        resolved = record["result"]["resolved"]
        return {"artifact_id": self.artifact_id, "reused_preview_id": self.artifact_id, "prepared_checksum": record["checksum"],
                "prepared_schema": SCHEMA, "prepared_config_sha256": record["config_sha256"],
                "fingerprint": resolved["fingerprint"], "seed": resolved["seed"], "sampler": resolved["placement"]["sampler"],
                "bindings": deepcopy(record["result"]["bindings"])}

    def initialize(self, config):
        record = self.to_record()
        verified = type(self).from_record(record, root=record["workspace"], config=config)
        return verified.state

    def write(self, path):
        _atomic_write(path, self.to_record())


class InitializationProvider(Protocol):
    def initialize(self, config) -> dict: ...


class PreparedInitializationPort(Protocol):
    def publish(self, result, *, cancel_event=None) -> PreparedInitialization: ...
    def load(self, artifact_id, config=None) -> PreparedInitialization: ...
    def pin_artifacts(self, artifact_ids) -> str: ...
    def release_pin(self, pin_id) -> None: ...
    def discard(self, artifact_id) -> None: ...
    def status(self) -> dict: ...
    def close(self) -> None: ...


class PreparedInitializationRepository:
    """Persistent bounded cache; attached run inputs live outside cache eviction."""
    def __init__(self, root, *, max_count=32, max_bytes=128 * 1024 * 1024,
                 ttl_seconds=900, clock=time.time):
        for name, value in (("max_count", max_count), ("max_bytes", max_bytes)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if isinstance(ttl_seconds, bool) or not math.isfinite(ttl_seconds) or ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive and finite")
        self.root = Path(root).resolve()
        self.directory = self.root / ".preparations"
        self.max_count, self.max_bytes, self.ttl_seconds = max_count, max_bytes, ttl_seconds
        self.clock = clock
        self._lock = threading.RLock()
        self._owned_pins = set()
        self._closed = False

    @contextmanager
    def _locked(self):
        with self._lock:
            if self._closed:
                raise PreparationError("Initialization preparation repository is closed")
            self.directory.mkdir(parents=True, exist_ok=True)
            import fcntl
            with (self.directory / "cache.lock").open("a+") as lock:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
                index_path = self.directory / "index.json"
                try:
                    index = json.loads(index_path.read_text()) if index_path.exists() else {"artifacts": {}, "pins": {}}
                    if not isinstance(index, dict) or not isinstance(index.get("artifacts"), dict) or not isinstance(index.get("pins"), dict):
                        raise ValueError("invalid index")
                    for identifier, meta in index["artifacts"].items():
                        self._path(identifier)
                        if (not isinstance(meta, dict) or type(meta.get("bytes")) is not int or meta["bytes"] < 0
                                or not isinstance(meta.get("last_access"), (int, float)) or not math.isfinite(meta["last_access"])):
                            raise ValueError("invalid artifact metadata")
                    for identifier, pin in index["pins"].items():
                        self._path(identifier)
                        if (not isinstance(pin, dict) or not isinstance(pin.get("artifacts"), list)
                                or not 1 <= len(pin["artifacts"]) <= 8 or not isinstance(pin.get("expires_at"), (int, float))
                                or not math.isfinite(pin["expires_at"])):
                            raise ValueError("invalid pin metadata")
                        for artifact_id in pin["artifacts"]:
                            self._path(artifact_id)
                except (ValueError, OSError) as error:
                    raise PreparationError("Prepared initialization cache index is unreadable") from error
                try:
                    yield index
                finally:
                    _atomic_write(index_path, index)

    def _path(self, artifact_id):
        if not isinstance(artifact_id, str) or not _TOKEN.fullmatch(artifact_id):
            raise PreparationError("Invalid prepared initialization identifier")
        return self.directory / (artifact_id + ".json")

    def _prune(self, index):
        now = self.clock()
        for pin_id, pin in list(index["pins"].items()):
            if pin["expires_at"] <= now:
                del index["pins"][pin_id]
                self._owned_pins.discard(pin_id)
        pinned = {identifier for pin in index["pins"].values() for identifier in pin["artifacts"]}
        expired = set()
        for identifier, meta in list(index["artifacts"].items()):
            path = self._path(identifier)
            if not path.exists() or (identifier not in pinned and meta["last_access"] + self.ttl_seconds <= now):
                path.unlink(missing_ok=True)
                del index["artifacts"][identifier]
                expired.add(identifier)
        # A crash may have published a file before publishing its cache index.
        # These files have never been admitted and are owned solely by this cache.
        for path in self.directory.glob("*.json"):
            if _TOKEN.fullmatch(path.stem) and path.stem not in index["artifacts"]:
                path.unlink(missing_ok=True)
        return pinned, expired

    def publish(self, result, *, cancel_event=None):
        _cancelled(cancel_event)
        result = result.to_record() if isinstance(result, PreparationResult) else deepcopy(result)
        envelope = {"schema": SCHEMA, "artifact_id": uuid.uuid4().hex,
                    "workspace": str(self.root), "created_at": self.clock(),
                    "config_sha256": _digest(result["resolved"]), "result": result}
        envelope["checksum"] = _digest(envelope)
        prepared = PreparedInitialization.from_record(envelope, root=self.root, config=result["resolved"])
        size = len(prepared.serialized.encode())
        if size > self.max_bytes:
            raise PreparationError("Prepared initialization exceeds the configured cache byte limit", code="PREPARATION_CAPACITY")
        with self._locked() as index:
            pinned, _ = self._prune(index)
            _cancelled(cancel_event)
            while len(index["artifacts"]) >= self.max_count or sum(v["bytes"] for v in index["artifacts"].values()) + size > self.max_bytes:
                choices = [(v["last_access"], key) for key, v in index["artifacts"].items() if key not in pinned]
                if not choices:
                    raise PreparationError("Prepared initialization cache is occupied by pinned batches. Finish or release a batch before preparing more.", code="PREPARATION_CAPACITY")
                _, oldest = min(choices)
                self._path(oldest).unlink(missing_ok=True)
                del index["artifacts"][oldest]
            path = self._path(prepared.artifact_id)
            prepared.write(path)
            try:
                _cancelled(cancel_event)
            except BaseException:
                path.unlink(missing_ok=True)
                raise
            index["artifacts"][prepared.artifact_id] = {"last_access": self.clock(), "bytes": size}
        return prepared

    def load(self, artifact_id, config=None):
        path = self._path(artifact_id)
        with self._locked() as index:
            _, expired = self._prune(index)
            if artifact_id not in index["artifacts"]:
                raise PreparationError("Prepared initialization expired. Prepare again." if artifact_id in expired else "Prepared initialization is unavailable. Prepare again.",
                                       code="PREPARATION_EXPIRED" if artifact_id in expired else "PREPARATION_UNAVAILABLE")
            if path.stat().st_size > self.max_bytes:
                raise PreparationError("Prepared initialization exceeds the configured cache byte limit")
            prepared = PreparedInitialization.read(path, root=self.root, config=config)
            index["artifacts"][artifact_id]["last_access"] = self.clock()
            return prepared

    def pin_artifacts(self, artifact_ids):
        if not isinstance(artifact_ids, (list, tuple)) or not 1 <= len(artifact_ids) <= 8:
            raise PreparationError("A preparation batch must contain between one and eight artifacts")
        for identifier in artifact_ids:
            self._path(identifier)
        identifiers = list(dict.fromkeys(artifact_ids))
        with self._locked() as index:
            self._prune(index)
            if len(index["pins"]) >= self.max_count:
                raise PreparationError("Too many pinned preparation batches", code="PREPARATION_CAPACITY")
            for identifier in identifiers:
                if identifier not in index["artifacts"]:
                    raise PreparationError("A batch preparation expired or is unavailable. Prepare all seeds again.", code="PREPARATION_UNAVAILABLE")
                PreparedInitialization.read(self._path(identifier), root=self.root)
            pin_id = uuid.uuid4().hex
            index["pins"][pin_id] = {"artifacts": identifiers, "expires_at": self.clock() + self.ttl_seconds}
            self._owned_pins.add(pin_id)
            return pin_id

    def release_pin(self, pin_id):
        if not isinstance(pin_id, str) or not _TOKEN.fullmatch(pin_id):
            raise PreparationError("Invalid preparation batch identifier")
        with self._locked() as index:
            index["pins"].pop(pin_id, None)
            self._owned_pins.discard(pin_id)
            self._prune(index)

    @contextmanager
    def pin(self, artifact_ids):
        pin_id = self.pin_artifacts(artifact_ids)
        try:
            yield pin_id
        finally:
            self.release_pin(pin_id)

    def discard(self, artifact_id):
        path = self._path(artifact_id)
        with self._locked() as index:
            pinned, _ = self._prune(index)
            if artifact_id in pinned:
                raise PreparationError("Prepared initialization is pinned by a batch", code="PREPARATION_PINNED")
            path.unlink(missing_ok=True)
            index["artifacts"].pop(artifact_id, None)

    def status(self):
        with self._locked() as index:
            pinned, _ = self._prune(index)
            return {"artifacts": len(index["artifacts"]), "bytes": sum(v["bytes"] for v in index["artifacts"].values()),
                    "pins": len(index["pins"]), "pinned_artifacts": len(pinned),
                    "max_count": self.max_count, "max_bytes": self.max_bytes, "ttl_seconds": self.ttl_seconds}

    def close(self):
        with self._lock:
            if self._closed:
                return
            if self._owned_pins:
                with self._locked() as index:
                    for pin_id in self._owned_pins:
                        index["pins"].pop(pin_id, None)
                    self._owned_pins.clear()
                    self._prune(index)
            self._closed = True
