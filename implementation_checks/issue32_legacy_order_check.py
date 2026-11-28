"""I32 legacy role-order compatibility across canonical transports and reuse."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile

from zombie_sim.config import ConfigError, ConfigurationService, initialize_world, resolve_config
from zombie_sim.engine import Simulation
from zombie_sim.initialization import (InitializationPreparationService, PreparationError,
    PreparationResult, PreparedInitialization, PreparedInitializationRepository)
from zombie_sim.read_tasks import ReadPool
from zombie_sim.storage import canonical


ROOT = Path(__file__).resolve().parents[1]


def check(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    report = {"passed": False, "checks": [], "scope": "Legacy insertion-order identity and scheduling across preparation, JSON/TOML, cache and isolated reads"}

    def passed(name, **details):
        report["checks"].append({"name": name, **details})

    def rejected(config, label):
        try:
            resolve_config(config)
        except ConfigError as error:
            assert "legacy_role_order" in str(error), (label, str(error))
            passed(label, message=str(error))
        else:
            raise AssertionError(label + " unexpectedly accepted")

    reference = json.loads((ROOT / "artifacts/issue32-fix/final-review/legacy-order-before-fix-reference.json").read_text())
    config = reference["config"]
    resolved = resolve_config(config)
    direct = initialize_world(config)
    expected_order = {"human_roles": ["WARRIOR", "DOCTOR"], "zombie_roles": ["TYRANT", "RUNNER"]}
    assert resolved["legacy_role_order"] == expected_order
    assert resolved["fingerprint"] == reference["historical_fingerprint"]
    assert hashlib.sha256(canonical(direct).encode()).hexdigest() == reference["state_sha256"]
    assert [[a["id"], a["role"]] for a in direct["agents"].values()] == reference["agent_roles"]
    assert "legacy_role_order" not in ConfigurationService().semantic_config(resolved)
    passed("both species retain pre-fix direct state, shuffle assignments and historical fingerprint")

    transported = json.loads(canonical(resolved))
    assert list(transported["population"]["human_roles"]) != expected_order["human_roles"]
    restored = resolve_config(transported)
    assert restored["fingerprint"] == resolved["fingerprint"]
    for key, names in expected_order.items():
        assert list(restored["population"][key]) == names
    assert initialize_world(transported) == direct
    passed("canonical JSON resolution restores both maps and the identical direct world")
    codec = ConfigurationService().codec
    assert initialize_world(codec.loads(codec.dumps(transported, "toml"), "toml")) == direct
    passed("TOML roundtrip retains explicit legacy ordering")

    frozen = deepcopy(config)
    del frozen["role_assignment_order"]
    frozen["fingerprint"] = reference["historical_fingerprint"]
    assert resolve_config(frozen)["legacy_role_order"] == expected_order
    assert initialize_world(frozen) == direct
    passed("unmarked historical resolved configuration keeps legacy ordering inference")

    modern = deepcopy(config)
    modern["role_assignment_order"] = "canonical_v2"
    modern_resolved = resolve_config(modern)
    assert "legacy_role_order" not in modern_resolved
    assert initialize_world(json.loads(canonical(modern_resolved))) == initialize_world(modern)
    passed("canonical_v2 remains marker-free and transport-independent")

    explicit = {"role_assignment_order": "legacy_insertion_v1", "world": {"length": 300, "width": 300},
                "agents": [{"id": "h1", "role": "WARRIOR", "x": 0, "y": 0},
                           {"id": "h2", "role": "DOCTOR", "x": 30, "y": 0},
                           {"id": "z1", "type": "Zombie", "role": "TYRANT", "x": 60, "y": 0},
                           {"id": "z2", "type": "Zombie", "role": "RUNNER", "x": 90, "y": 0}]}
    explicit_resolved = resolve_config(explicit)
    assert explicit_resolved["legacy_role_order"] == expected_order
    assert initialize_world(json.loads(canonical(explicit_resolved))) == initialize_world(explicit)
    passed("explicit-agent role maps derive their durable order after population derivation")

    invalid_markers = [None, [], {}, {**expected_order, "extra": []},
                       {**expected_order, "human_roles": ["WARRIOR", "WARRIOR"]},
                       {**expected_order, "human_roles": ["WARRIOR"]},
                       {**expected_order, "human_roles": ["WARRIOR", "SCOUT"]},
                       {**expected_order, "human_roles": ["WARRIOR", {}]},
                       {**expected_order, "human_roles": "WARRIOR,DOCTOR"}]
    for index, marker in enumerate(invalid_markers):
        rejected({**config, "legacy_role_order": marker}, "invalid marker shape/member " + str(index + 1) + " is rejected")
    rejected({**modern, "legacy_role_order": expected_order}, "legacy marker with canonical_v2 is rejected")
    rejected({**explicit, "legacy_role_order": {"human_roles": [], "zombie_roles": []}}, "explicit-derived role mismatch is rejected")

    service = InitializationPreparationService()
    result = service.prepare(config)
    for result_copy in (result, PreparationResult.from_record(json.loads(canonical(result.to_record())))):
        assert result_copy.state == direct
        assert result_copy.resolved["legacy_role_order"] == expected_order
        for key, names in expected_order.items():
            assert list(result_copy.resolved["population"][key]) == names
    passed("prepared result reports the actual ordered legacy configuration after canonical serialization")

    with tempfile.TemporaryDirectory(prefix="issue32-legacy-") as temporary:
        repository = PreparedInitializationRepository(temporary)
        artifact = repository.publish(result)
        attached_path = Path(temporary) / "attached-input.json"
        artifact.write(attached_path)
        attached = PreparedInitialization.read(attached_path, root=temporary, config=transported)
        assert attached.initialize(transported) == direct
        assert attached.resolved["legacy_role_order"] == expected_order
        for key in expected_order:
            reversed_config = deepcopy(config)
            reversed_config["population"][key] = dict(reversed(list(config["population"][key].items())))
            assert resolve_config(reversed_config)["fingerprint"] == resolved["fingerprint"]
            assert initialize_world(reversed_config) != direct
            try:
                repository.load(artifact.artifact_id, reversed_config)
            except PreparationError as error:
                assert error.code == "PREPARATION_STALE"
            else:
                raise AssertionError(key + " reversed order reused incorrect initialization")
            passed(key + " reversal retains historical fingerprint but is rejected by full prepared binding")
        for backend in ("memory", "sqlite"):
            with Simulation(config, workers=1, backend=backend, run_id="legacy-reference") as ordinary:
                with Simulation(transported, workers=1, backend=backend, run_id="legacy-reference", initializer=attached) as reused:
                    assert ordinary.queue == reused.queue
                    assert ordinary.history.runtime_at(0)["queue"] == reused.history.runtime_at(0)["queue"]
                    ordinary.advance_until(1, return_snapshot=False)
                    reused.advance_until(1, return_snapshot=False)
                    assert ordinary.state == reused.state
                    assert ordinary.history.events() == reused.history.events()
                    assert ordinary.decisions == reused.decisions and ordinary.random_draws == reused.random_draws
            passed(backend + " legacy prepared startup queue and future state/events/decisions/draws match direct")
        repository.close()

    with tempfile.TemporaryDirectory(prefix="issue32-legacy-reader-") as temporary:
        from zombie_sim.application import RunManager
        manager = RunManager(temporary)
        manager.close()
        readers = ReadPool(temporary, size=1)
        try:
            isolated = PreparationResult.from_record(readers.call("prepare", config))
            assert isolated.state == direct
            assert isolated.resolved["legacy_role_order"] == expected_order
            assert [a["role"] for a in isolated.state["agents"].values()] == [a["role"] for a in direct["agents"].values()]
            passed("isolated preparation retains both species' legacy assignment and entity order")
        finally:
            readers.close()
        assert readers.status()["processes"] == []
    report["passed"] = True
    report["check_count"] = len(report["checks"])
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"passed": True, "checks": report["check_count"], "output": str(output)}))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="artifacts/issue32-fix/legacy-order-v1")
    check(parser.parse_args().output)
