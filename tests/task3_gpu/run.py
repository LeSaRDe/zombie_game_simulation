"""Retained, explicit-scope runner for the supplemental execution assertions."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import unittest

from . import suite


class Result(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.rows = []

    def startTest(self, test):
        self.started = time.monotonic()
        super().startTest(test)

    def record(self, test, status, detail=None):
        self.rows.append({"case": test.id(), "status": status, "detail": detail,
                          "wall_seconds": time.monotonic() - getattr(self, "started", time.monotonic())})

    def addSuccess(self, test):
        super().addSuccess(test)
        self.record(test, "PASS")

    def addFailure(self, test, error):
        super().addFailure(test, error)
        self.record(test, "FAIL", self._exc_info_to_string(error, test))

    def addError(self, test, error):
        super().addError(test, error)
        self.record(test, "ERROR", self._exc_info_to_string(error, test))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.record(test, "SKIP", reason)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--profile", choices=("cpu", "gpu"), default="gpu")
    parser.add_argument("--case", action="append")
    args = parser.parse_args(argv)
    root = Path(args.output).resolve()
    root.mkdir(parents=True, exist_ok=False)
    suite.OUTPUT = str(root)
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    loader = unittest.TestLoader()
    classes = [suite.CPUContract] + ([suite.GPUContract] if args.profile == "gpu" else [])
    tests = [test for cls in classes for test in loader.loadTestsFromTestCase(cls)]
    if args.case:
        requested = set(args.case)
        tests = [test for test in tests if test.id() in requested]
        if {test.id() for test in tests} != requested:
            raise ValueError("An unknown or out-of-profile case was requested")
    selected = [test.id() for test in tests]
    frozen = Path(__file__).with_name("freeze.json")
    freeze = json.loads(frozen.read_text())
    for name, expected in freeze["files"].items():
        if hashlib.sha256((frozen.parent / name).read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"Frozen supplemental source changed: {name}")
    report = {"schema": "zombie-sim/task3-gpu-supplement-v1", "profile": args.profile,
              "selected_cases": selected, "status": "RUNNING", "python": sys.executable,
              "freeze_sha256": hashlib.sha256(frozen.read_bytes()).hexdigest()}
    target = root / "report.json"
    target.write_text(json.dumps(report, indent=2) + "\n")
    with (root / "unittest.log").open("w") as stream:
        result = unittest.TextTestRunner(stream=stream, verbosity=2, resultclass=Result).run(unittest.TestSuite(tests))
    report.update(status="PASS" if result.wasSuccessful() and not result.skipped and len(result.rows) == len(selected) else "FAIL",
                  rows=result.rows, tests_run=result.testsRun, skipped=len(result.skipped))
    target.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"status": report["status"], "tests_run": result.testsRun, "report": str(target)}))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
