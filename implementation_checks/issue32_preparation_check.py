"""Independent I32 preparation, distribution-preservation and cache checks."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import random
import tempfile
import threading
from unittest.mock import patch

from zombie_sim.config import ConfigurationService, PlacementError, initialize_world, resolve_config
from zombie_sim.initialization import (InitializationPreparationService, InitializationStateCodec, PreparationError,
    PreparedInitialization, PreparedInitializationRepository, _digest)
from zombie_sim.read_tasks import ReadPool


ROOT = Path(__file__).resolve().parents[1]


def check(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    report = {"passed": False, "checks": [], "scope": "I32 independent placement/reference, immutable artifacts, bounded retention and reader errors"}

    def passed(name, **details):
        report["checks"].append({"name": name, **details})

    def reject(name, operation, code=None):
        try:
            operation()
        except PreparationError as error:
            if code:
                assert error.code == code, (name, error.code, code)
            passed(name, code=error.code)
            return
        raise AssertionError(name + " unexpectedly succeeded")

    simple = {"seed": 19, "world": {"length": 200, "width": 200}, "population": {"humans": 3, "zombies": 2}}
    service = InitializationPreparationService()
    import zombie_sim
    from zombie_sim.initialization import _LOADED_BUILD
    assert _LOADED_BUILD == zombie_sim._loaded_build_digest
    with patch("zombie_sim.initialization.current_build_digest", return_value="0" * 64):
        reject("package-start source binding rejects later code drift", lambda: service.prepare(simple), "PREPARATION_STALE")
    with patch("zombie_sim.registry.source_hashes", return_value={}):
        reject("loaded ontology binding rejects later source/provenance drift", lambda: service.prepare(simple), "PREPARATION_STALE")
    result = service.prepare(simple)
    direct = initialize_world(simple)
    assert result.state == direct
    assert "run_id" not in result.state
    passed("prepared semantic state exactly matches direct initialization")
    explicit = service.prepare({"agents": [{"id": "h", "x": 0, "y": 0}, {"id": "z", "type": "Zombie", "x": 20, "y": 20}]})
    assert explicit.diagnostics["agent_count"] == 2
    assert explicit.diagnostics["population"]["humans"] == explicit.diagnostics["population"]["zombies"] == 1
    imported = service.prepare({"state_import": True, "agents": [{"id": "a", "life": 0, "x": 1, "y": 1}],
                                "remains": [{"id": "r", "source_agent_id": "a", "x": 1, "y": 1, "biomass": 4}]})
    assert imported.diagnostics["agent_count"] == 1 and imported.diagnostics["sampler_version"] == "validated_explicit_state_v1"
    passed("explicit and imported diagnostics count actual initialized agents")

    # Reference loop uses only the stated distances and independent uniform draws.
    rng = random.Random("19:placement:v1")
    kinds = ["Human"] * 3 + ["Zombie"] * 2
    proposals = 0
    for attempt in range(1, 10001):
        points = []
        for kind in kinds:
            point = (rng.random() * 200, rng.random() * 200)
            proposals += 1
            if any(math.dist(point, previous) < (2 if kind == old_kind else 15) for old_kind, previous in points):
                break
            points.append((kind, point))
        else:
            break
    else:
        raise AssertionError("Reference sampler unexpectedly exhausted")
    assert [(a["type"], (a["x"], a["y"])) for a in direct["agents"].values()] == points
    assert direct["initialization"]["attempts"] == attempt
    assert direct["initialization"]["proposals"] == proposals
    passed("exact sampler retains independent reference positions, attempts and RNG proposals", attempts=attempt, proposals=proposals)

    actual_path = ROOT / "artifacts/issue32-review/user-config/ecf295485c124a2c8a17a5ac0a215118.json"
    actual = json.loads(actual_path.read_text())["config"]
    resolve_config(actual)
    try:
        service.prepare(actual)
    except PlacementError as error:
        assert error.code == "PLACEMENT_EXACT_EXHAUSTED"
        assert error.path == "placement"
        assert error.details["attempts"] == 10000
        assert error.details["agent_count"] == 40
        assert error.details["seed"] == 42
        assert error.details["world"]["length"] == error.details["world"]["width"] == 20
        assert error.details["constraints_relaxed"] is False
        assert error.details["fallback_occurred"] is False
        assert error.details["infeasibility_proven"] is False
        passed("actual feasible 40-agent exhaustion carries exact structured diagnostics", details=error.details)
    else:
        raise AssertionError("Actual captured configuration unexpectedly initialized")

    from zombie_sim.domain import make_agent
    blocked = resolve_config({"population": {"humans": 1, "zombies": 0}, "world": {"length": 1, "width": 1},
                              "barriers": [{"id": "wall", "type": "Obstacle", "footprint": [0, 0, 1, 1]}],
                              "placement": {"max_point_attempts": 3}})
    try:
        ConfigurationService().place([make_agent(1)], blocked)
    except PlacementError as error:
        assert error.code == "PLACEMENT_STATIC_REGION_EXHAUSTED" and error.details["proposals"] == 3
        passed("static-region exhaustion has distinct stage and exact proposal budget")
    else:
        raise AssertionError("blocked static proposal unexpectedly succeeded")
    relocation = {"world": {"length": 1, "width": 1}, "population": {"humans": 2, "zombies": 0},
                  "placement": {"sampler": "relocation", "allow_approximate": True, "max_point_attempts": 2}}
    try:
        service.prepare(relocation)
    except PlacementError as error:
        assert error.code == "PLACEMENT_RELOCATION_EXHAUSTED" and error.details["approximate"] is True
        assert error.details["fallback_occurred"] is False
        passed("explicit relocation can fail with its own bounded diagnostic")
    else:
        raise AssertionError("infeasible relocation unexpectedly succeeded")

    custom = ConfigurationService(agent_factory=lambda *a, **k: None)
    reject("custom agent factory cannot be silently bypassed", lambda: InitializationPreparationService(custom).prepare(simple), "PREPARATION_UNSUPPORTED")
    class CustomConfiguration(ConfigurationService):
        pass
    reject("custom configuration class requires explicit integration", lambda: InitializationPreparationService(CustomConfiguration()).prepare(simple), "PREPARATION_UNSUPPORTED")
    for method in ("initialize", "place", "semantic_config"):
        with patch.object(ConfigurationService, method, side_effect=AssertionError("Customized hook must not be bypassed")):
            reject("class-level " + method + " customization requires explicit integration", lambda: service.prepare(simple), "PREPARATION_UNSUPPORTED")

    with tempfile.TemporaryDirectory(prefix="issue32-preparation-") as temporary:
        root = Path(temporary)
        now = [1000.0]
        repository = PreparedInitializationRepository(root, max_count=2, ttl_seconds=10, clock=lambda: now[0])
        prepared = repository.publish(result)
        assert not (root / "manager.sqlite").exists() and not (root / "runs").exists()
        passed("preparation publication creates no simulation catalog, run or writer")
        with patch.object(ConfigurationService, "place", side_effect=AssertionError("Sampler called twice")):
            assert repository.load(prepared.artifact_id, simple).initialize(simple) == direct
        passed("matching artifact reuse does not invoke the sampler")

        detached = prepared.state
        detached["agents"].clear()
        assert len(prepared.state["agents"]) == 5
        detached = prepared.resolved
        detached["seed"] = 123
        assert prepared.resolved["seed"] == 19
        audit = prepared.audit
        audit["seed"] = 123
        assert prepared.audit["seed"] == 19
        passed("artifact properties and audit return independent mutable copies")

        for name, change in (("seed", {"seed": 20}), ("execution", {"execution": {"workers": 1}}),
                             ("population", {"population": {"humans": 2, "zombies": 2}})):
            altered = deepcopy(simple)
            altered.update(change)
            reject(name + " mismatch rejects reuse", lambda altered=altered: repository.load(prepared.artifact_id, altered), "PREPARATION_STALE")
        reject("cross-workspace copy rejected", lambda: PreparedInitialization.from_record(prepared.to_record(), root=root / "other", config=simple))
        tampered = prepared.to_record()
        changed_state = InitializationStateCodec.decode(tampered["result"]["state"])
        changed_state["agents"]["1"]["life"] = 1
        tampered["result"]["state"] = InitializationStateCodec.encode(changed_state)
        reject("tampered semantic state checksum rejected", lambda: PreparedInitialization.from_record(tampered, root=root, config=simple))
        reordered = prepared.to_record()
        reordered["result"]["state"]["value"]["items"].reverse()
        reject("mapping insertion order is bound by the artifact checksum", lambda: PreparedInitialization.from_record(reordered, root=root, config=simple))
        old_bindings = prepared.to_record()
        old_bindings["result"]["bindings"]["build_sha256"] = "0" * 64
        old_bindings.pop("checksum")
        old_bindings["checksum"] = _digest(old_bindings)
        reject("stale build binding rejected independently of envelope checksum", lambda: PreparedInitialization.from_record(old_bindings, root=root, config=simple), "PREPARATION_STALE")
        reject("opaque identifier prevents directory traversal", lambda: repository.load("../../run.sqlite", simple))

        attached = root / "admitted" / "prepared-initialization.json"
        prepared.write(attached)
        pin = repository.pin_artifacts([prepared.artifact_id])
        second = repository.publish(result)
        third = repository.publish(result)
        reject("LRU eviction cannot evict a pinned input", lambda: repository.load(second.artifact_id, simple), "PREPARATION_UNAVAILABLE")
        assert repository.load(prepared.artifact_id, simple).state == direct
        assert repository.status()["artifacts"] == 2
        passed("bounded count eviction retains pinned input")
        pinned_third = repository.pin_artifacts([third.artifact_id])
        reject("fully pinned cache reports bounded capacity", lambda: repository.publish(result), "PREPARATION_CAPACITY")
        reject("pinned input cannot be explicitly discarded", lambda: repository.discard(prepared.artifact_id), "PREPARATION_PINNED")
        repository.release_pin(pinned_third)
        repository.release_pin(pin)
        repository.release_pin(pin)
        passed("pin release is idempotent")

        now[0] += 11
        reject("idle TTL expires unclaimed preparation", lambda: repository.load(prepared.artifact_id, simple), "PREPARATION_EXPIRED")
        assert PreparedInitialization.read(attached, root=root, config=simple).initialize(simple) == direct
        passed("attached admitted input survives cache expiry")
        repository.close()
        restarted = PreparedInitializationRepository(root, ttl_seconds=10, clock=lambda: now[0])
        assert PreparedInitialization.read(attached, root=root, config=simple).state == direct
        restarted_input = restarted.publish(result)
        restarted.close()
        again = PreparedInitializationRepository(root, ttl_seconds=10, clock=lambda: now[0])
        assert again.load(restarted_input.artifact_id, simple).state == direct
        passed("repository restart retains valid immutable inputs")

        pin = again.pin_artifacts([restarted_input.artifact_id])
        now[0] += 11
        assert again.status()["pins"] == 0
        reject("expired pin does not retain artifact indefinitely", lambda: again.load(restarted_input.artifact_id, simple), "PREPARATION_UNAVAILABLE")
        reject("batch pin cannot exceed eight seeds", lambda: again.pin_artifacts([prepared.artifact_id] * 9))
        reject("malformed nested pin input is a structured validation error", lambda: again.pin_artifacts([[prepared.artifact_id]]))
        cancelled = threading.Event()
        cancelled.set()
        from zombie_sim.application import ViewCancelled
        try:
            again.publish(result, cancel_event=cancelled)
        except ViewCancelled:
            assert again.status()["artifacts"] == 0
            passed("cancelled preparation is not published")
        else:
            raise AssertionError("cancelled publication accepted")
        tiny = PreparedInitializationRepository(root / "tiny", max_bytes=1)
        reject("single artifact respects byte limit", lambda: tiny.publish(result), "PREPARATION_CAPACITY")
        tiny.close()
        again.close()

    # Dictionary equality hides insertion-order differences. IDs above nine
    # expose JSON key sorting that changes scheduling serials at construction.
    from zombie_sim.engine import Simulation
    from fractions import Fraction
    sample = {"second": {"z": 1, "a": 2}, "first": (Fraction(1, 3), {2: "two", 1: "one"}), "$runtime_type": "literal"}
    decoded = InitializationStateCodec.decode(InitializationStateCodec.encode(sample))
    assert decoded == sample and list(decoded) == list(sample)
    assert list(decoded["second"]) == ["z", "a"] and list(decoded["first"][1]) == [2, 1]
    assert isinstance(decoded["first"], tuple) and isinstance(decoded["first"][0], Fraction)
    passed("ordered state codec preserves nested mapping order and runtime scalar/container types")
    ordered_config = {"population": {"humans": 12, "zombies": 2}, "world": {"length": 300, "width": 300},
                      "seed": 42, "execution": {"workers": 1}, "horizon": 4}
    with tempfile.TemporaryDirectory(prefix="issue32-ordered-state-") as temporary:
        repo = PreparedInitializationRepository(temporary)
        prepared = repo.publish(service.prepare(ordered_config))
        assert list(prepared.state["agents"]) == [str(i) for i in range(1, 15)]
        for backend in ("memory", "sqlite"):
            with Simulation(ordered_config, backend=backend, workers=1, run_id="ordered-reference") as direct:
                with Simulation(ordered_config, backend=backend, workers=1, run_id="ordered-reference", initializer=prepared) as reused:
                    assert direct.queue == reused.queue
                    assert direct.history.runtime_at(0)["queue"] == reused.history.runtime_at(0)["queue"]
                    direct.advance_until(1, return_snapshot=False)
                    reused.advance_until(1, return_snapshot=False)
                    assert direct.state == reused.state
                    assert direct.history.events() == reused.history.events()
                    assert direct.random_draws == reused.random_draws and direct.decisions == reused.decisions
            passed("14-agent " + backend + " prepared/direct startup queues and future states/events/decisions/draws match")
        repo.close()

    with tempfile.TemporaryDirectory(prefix="issue32-readpool-") as temporary:
        # Read workers open an existing catalog read-only; this test-owned one has no runs.
        from zombie_sim.application import RunManager
        manager = RunManager(temporary)
        manager.close()
        readers = ReadPool(temporary, size=1)
        try:
            try:
                readers.call("prepare", actual)
            except PlacementError as error:
                assert error.code == "PLACEMENT_EXACT_EXHAUSTED" and error.path == "placement"
                assert error.details["attempts"] == 10000 and error.details["agent_count"] == 40
                passed("real reader process preserves PlacementError type and detailed counters")
            else:
                raise AssertionError("reader placement unexpectedly succeeded")
            isolated = readers.call("prepare", ordered_config)
            isolated_state = InitializationStateCodec.decode(isolated["state"])
            reference_state = initialize_world(ordered_config)
            from zombie_sim.storage import canonical
            # Agent property dictionaries already have hash-seed-dependent key
            # order in independently initialized processes. Entity collection
            # order and the actual scheduling/evolution contract must still match.
            assert canonical(isolated_state) == canonical(reference_state)
            for collection in ("agents", "barriers", "shelters", "stockpiles", "remains", "episodes", "signals", "reservations"):
                assert list(isolated_state[collection]) == list(reference_state[collection])
            isolated_repo = PreparedInitializationRepository(temporary)
            isolated_prepared = isolated_repo.publish(isolated)
            with Simulation(ordered_config, workers=1, run_id="cross-process-reference") as direct:
                with Simulation(ordered_config, workers=1, run_id="cross-process-reference", initializer=isolated_prepared) as reused:
                    assert direct.queue == reused.queue
                    direct.advance_until(1, return_snapshot=False)
                    reused.advance_until(1, return_snapshot=False)
                    assert direct.state == reused.state and direct.history.events() == reused.history.events()
                    assert direct.decisions == reused.decisions and direct.random_draws == reused.random_draws
            isolated_repo.close()
            passed("real isolated 14-agent preparation preserves canonical state, collection order, startup queue and future trace")
        finally:
            readers.close()
        assert readers.status()["processes"] == []
        passed("reader cleanup releases all owned processes")

    report["passed"] = True
    report["check_count"] = len(report["checks"])
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"passed": True, "checks": report["check_count"], "output": str(output)}))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="artifacts/issue32-fix/preparation-check")
    check(parser.parse_args().output)
