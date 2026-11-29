"""Qualify the declared CPU scope against one unchanged source snapshot.

Scaling and mid-world training resume are separate profiles. This command never
promotes an omitted profile, a historical report, or a smoke run to a release.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def sources():
    result = {}
    for directory in ("src/zombie_sim", "gui/src", "tests/task3", "tests/spec", "tests/architecture"):
        for path in sorted((ROOT / directory).rglob("*")):
            if path.is_file() and path.suffix in {".py", ".ts", ".tsx", ".json"} and "__pycache__" not in path.parts:
                result[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    for relative in ("tests/source_manifest.json", "prompts/zombie_game_plans.md", "src/zombie_sim/static/index.html", "scripts/qualify_task3.py"):
        result[relative] = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
    for path in (ROOT / "src/zombie_sim/static/assets").glob("*"):
        if path.is_file():
            result[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--framework", action="store_true", help="Also run legacy regression, architecture, harness and differential gates")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    before = sources()
    report = {"schema": "zombie-sim/task3-cpu-qualification-v1", "status": "RUNNING",
              "started_utc": datetime.now(timezone.utc).isoformat(), "source_sha256": before,
              "python": sys.version, "executable": sys.executable, "commands": [],
              "scope": "Task 3 CPU, training mechanics, integration and browser",
              "omitted_profiles": ["scale", "optional-mid-resume"],
              "full_scale_release_qualified": False, "learned_capability_qualified": False,
              "scientific_emergence_qualified": False}
    commands = [
        ("task3-audit", [sys.executable, "-m", "tests.task3.audit_suite"]),
        ("task3-harness", [sys.executable, "-m", "tests.task3.harness.run", "--output", str(output / "harness")]),
        ("task3-acceptance", [sys.executable, "-m", "tests.task3.run_acceptance", "--adapter", "tests.task3.adapters.production:create_adapter",
                              "--profile", "cpu-core", "--profile", "cpu-training", "--profile", "integration", "--profile", "browser",
                              "--output", str(output / "acceptance")]),
        ("task3-evidence", [sys.executable, "-m", "tests.task3.audit_suite", "--evidence", str(output / "acceptance")]),
    ]
    if args.framework:
        commands.extend([
            ("legacy-audit", [sys.executable, "-m", "tests.audit_suite"]),
            ("legacy-harness", [sys.executable, "-m", "unittest", "discover", "-s", "tests/harness", "-v"]),
            ("architecture", [sys.executable, "-m", "unittest", "discover", "-s", "tests/architecture", "-v"]),
            ("formal-harness", [str(ROOT / "ontology/formal_v0.1/.venv/bin/python"), "-m", "unittest", "discover", "-s", "tests/formal_harness", "-v"]),
        ])
        for tier in ("core", "statistical", "training", "browser", "performance"):
            commands.append(("legacy-" + tier, [sys.executable, "-m", "tests.run_acceptance", "--adapter", "zombie_sim.testing:create_adapter",
                             "--tier", tier, "--timeout", "300", "--report", str(output / ("legacy-" + tier + ".json"))]))
        for match in ("LIF_worked_population_accounting_K", "POL_", "FORMAL_actual"):
            commands.append((match, [sys.executable, "-m", "tests.run_acceptance", "--adapter", "zombie_sim.testing:create_adapter",
                             "--match", match, "--timeout", "180", "--report", str(output / (match + ".json"))]))
        commands.append(("differential-default", [sys.executable, "scripts/deep_oop_differential.py", "--output", str(output / "differential-default")]))
        commands.append(("differential-custom", [sys.executable, "scripts/deep_oop_differential.py", "--corpus", "artifacts/deep-oop-refactor/legacy-custom-corpus-v2",
                                                 "--output", str(output / "differential-custom")]))
    environment = dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONDONTWRITEBYTECODE="1")

    def save():
        (output / "qualification.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")

    save()
    for name, command in commands:
        start = time.monotonic()
        log = output / (name + ".log")
        print("RUN " + name, flush=True)
        with log.open("w") as stream:
            result = subprocess.run(command, cwd=ROOT, env=environment, stdout=stream, stderr=subprocess.STDOUT)
        report["commands"].append({"name": name, "command": command, "returncode": result.returncode,
                                   "seconds": time.monotonic() - start, "log": str(log),
                                   "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest()})
        save()
        print(("PASS " if result.returncode == 0 else "FAIL ") + name, flush=True)
    after = sources()
    report["changed_sources"] = [p for p in sorted(before.keys() | after.keys()) if before.get(p) != after.get(p)]
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    report["status"] = "PASS" if not report["changed_sources"] and all(c["returncode"] == 0 for c in report["commands"]) else "FAIL"
    save()
    print(report["status"] + ": " + report["scope"], flush=True)
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
