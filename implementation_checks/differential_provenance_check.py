"""Bounded negative checks for the separately validated differential provenance."""
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import argparse
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    path = ROOT / "scripts/deep_oop_differential.py"
    spec = spec_from_file_location("checked_differential", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    old_path = ROOT / "artifacts/deep-oop-refactor/legacy-corpus-v4/movement-memory-1/trace.json"
    new_path = ROOT / "artifacts/issues28-31-fix/qualification-v4/differential-default/movement-memory-1-fresh/trace.json"
    old, new = (json.loads(p.read_text()) for p in (old_path, new_path))
    original = deepcopy(old)
    checks = []

    def rejected(name, operation, message):
        try:
            operation()
        except AssertionError as exc:
            assert message in str(exc), (name, str(exc))
            checks.append({"name": name, "status": "PASS", "rejection": str(exc)})
        else:
            raise AssertionError(f"{name}: corrupt evidence was accepted")

    def provenances(capture):
        return (capture[0]["world"]["source_provenance"], capture[0]["runtime"]["config"]["provenance"])

    projected_old = module.compatibility_projection(old)
    projected_new = module.compatibility_projection(new)
    assert not module.differing_paths(projected_old, projected_new)
    assert old == original
    checks.append({"name": "actual retained/current traces agree and inputs stay unchanged", "status": "PASS"})

    changed = deepcopy(old)
    for p in provenances(changed):
        p["source_hashes"]["manifest.json"] = "0" * 64
    rejected("untrusted capture manifest", lambda: module.compatibility_projection(changed), "outside the exact reviewed chain")
    changed = deepcopy(old)
    for p in provenances(changed):
        p["source_hashes"]["requirements"] = "0" * 64
    rejected("untrusted requirements", lambda: module.compatibility_projection(changed), "no reviewed plan bytes")
    changed = deepcopy(old)
    for p in provenances(changed):
        p["plan_source_matches_manifest"] = False
    rejected("lying provenance flag", lambda: module.compatibility_projection(changed), "misreports its actual plan provenance")
    changed = deepcopy(old)
    changed[0]["runtime"]["config"]["provenance"] = deepcopy(new[0]["runtime"]["config"]["provenance"])
    rejected("inconsistent world/runtime provenance", lambda: module.compatibility_projection(changed), "disagree about plan provenance")

    with TemporaryDirectory(prefix="zombie-provenance-negative-") as directory:
        sandbox = Path(directory)
        for relative, _ in (*module.TRUSTED_MANIFESTS, *module.TRUSTED_PLANS):
            dest = sandbox / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((ROOT / relative).read_bytes())
        with patch.object(module, "ROOT", sandbox):
            relative, fingerprint = module.TRUSTED_MANIFESTS[1]
            manifest_path = sandbox / relative
            original_manifest = manifest_path.read_bytes()
            manifest_path.write_bytes(original_manifest + b"\n")
            rejected("tampered archived manifest bytes", module.trusted_plan_provenance, "manifest bytes changed")
            data = json.loads(original_manifest)
            data["ontology_version"] = "tampered-ontology"
            manifest_path.write_text(json.dumps(data))
            changed_chain = list(module.TRUSTED_MANIFESTS)
            changed_chain[1] = (relative, module.digest(manifest_path))
            with patch.object(module, "TRUSTED_MANIFESTS", tuple(changed_chain)):
                rejected("ontology semantics changed even under a matching test pin", module.trusted_plan_provenance, "differ beyond source_plan_sha256")
            manifest_path.write_bytes(original_manifest)
            prior_plan = sandbox / module.TRUSTED_PLANS[0][0]
            prior_plan.write_bytes(prior_plan.read_bytes() + b"\n")
            rejected("tampered retained plan bytes", module.trusted_plan_provenance, "requirements bytes changed")

    for name, location, key in (("gameplay drift", "world", "revision"), ("runtime drift", "runtime", "_counter")):
        changed = deepcopy(new)
        changed[0][location][key] = "deliberate-drift"
        differences = module.differing_paths(projected_old, module.compatibility_projection(changed))
        assert differences and any(d["path"] == f"/0/{location}/{key}" for d in differences), differences
        checks.append({"name": name, "status": "PASS", "differences": differences})

    report = {"passed": True, "checks": checks, "comparator_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
              "check_script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "separately_validated_provenance_paths": list(module.PROVENANCE_ONLY_PATHS)}
    (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"passed": True, "checks": len(checks), "report": str(args.output / "report.json")}))


if __name__ == "__main__":
    main()
