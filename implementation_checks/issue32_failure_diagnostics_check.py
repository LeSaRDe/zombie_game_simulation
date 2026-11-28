"""Failure diagnostics must never replace an exception or strand its receipt."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile
import threading

from zombie_sim.read_tasks import ReadOperationRegistry


class DiagnosticProbeError(ValueError):
    code = "MODEL_START_FAILED"
    path = "model"


class GetterProbeError(ValueError):
    code = "MODEL_START_FAILED"
    path = "model"

    @property
    def details(self):
        raise RuntimeError("broken diagnostic getter")


class DiagnosticProbeRegistry(ReadOperationRegistry):
    def __init__(self, manager):
        super().__init__(manager)
        self.register("diagnostic_failure", self.failure)

    def failure(self, kind):
        if kind == "getter":
            raise GetterProbeError("the actual initialization cause")
        error = DiagnosticProbeError("the actual initialization cause")
        error.details = {"reason": "structured failure", "attempts": 3} if kind == "json" else {"lock": threading.Lock()}
        raise error


def check(output):
    from zombie_sim.application import RunManager
    from zombie_sim.diagnostics import FailureDiagnostics
    from zombie_sim.read_tasks import ReadPool
    from zombie_sim.registry import OntologyCatalog

    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    report = {"status": "RUNNING", "checks": [], "scope": "Safe optional error diagnostics, actual isolated error transport and catalog extension compatibility"}
    def passed(name):
        report["checks"].append(name)
    def captured(details):
        error = DiagnosticProbeError("original cause")
        error.details = details
        record = FailureDiagnostics.capture(error).to_record()
        assert record["code"] == "MODEL_START_FAILED" and record["path"] == "model"
        return record

    native = {"reason": "placement exhausted", "attempts": 10000, "finite": 0.5, "flag": False, "list": [1, "two", None]}
    assert captured(native)["details"] == native
    passed("JSON-native diagnostics are retained exactly")
    for name, value in (("opaque object", object()), ("unpickleable lock", threading.Lock()),
                        ("tuple", (1, 2)), ("set", {1}), ("non-string key", {1: "bad"}),
                        ("nonfinite float", float("nan")), ("infinite float", float("inf")),
                        ("oversize string", "x" * 1_000_000), ("oversize integer", 1 << 100_000),
                        ("too many nodes", [None] * 100_000)):
        assert "details" not in captured({"unsafe": value}), name
        passed(name + " is omitted without losing the original diagnostic code")
    cycle = {}; cycle["self"] = cycle
    assert "details" not in captured(cycle)
    passed("cyclic details are omitted")
    deep = {}
    for _ in range(100):
        deep = {"nested": deep}
    assert "details" not in captured(deep)
    passed("deep details are omitted within the depth bound")
    getter = FailureDiagnostics.capture(GetterProbeError("actual failure")).to_record()
    assert getter == {"code": "MODEL_START_FAILED", "path": "model"}
    passed("faulty optional getter cannot mask the original exception")
    class BadCode(ValueError):
        @property
        def code(self):
            raise KeyboardInterrupt("diagnostic getter interrupted")
        path = "placement"
        details = {"actual": True}
    assert FailureDiagnostics.capture(BadCode("actual failure")).to_record() == {"path": "placement", "details": {"actual": True}}
    passed("BaseException in an optional getter cannot interrupt failure reporting")
    error = DiagnosticProbeError("actual failure")
    error.code = object(); error.path = 27; error.details = {"valid": True}
    assert FailureDiagnostics.capture(error).to_record() == {"details": {"valid": True}}
    passed("code and path accept only native strings")
    shared = [1, {"safe": "value"}]
    error = DiagnosticProbeError("actual failure"); error.details = {"one": shared, "two": shared}
    stable = FailureDiagnostics.capture(error)
    detached = stable.to_record(); detached["details"]["one"].clear(); shared.clear()
    assert stable.to_record()["details"]["one"] == [1, {"safe": "value"}]
    passed("shared input references are copied safely and the captured record is immutable")
    assert len(json.dumps(stable.to_record()).encode()) < 128 * 1024

    class ExtendedCatalog(OntologyCatalog):
        def source_hashes(self):
            return {**super().source_hashes(), "extension_action_count": str(len(self.actions))}
    extended = ExtendedCatalog()
    assert extended.source_hashes()["extension_action_count"] == "29"
    assert "extension_action_count" not in extended.loaded_source_hashes
    passed("catalog construction avoids virtual source hooks before extension state exists")

    with tempfile.TemporaryDirectory(prefix="i32-diagnostic-reader-") as workspace:
        manager = RunManager(workspace); manager.close()
        readers = ReadPool(workspace, size=1, registry_factory=DiagnosticProbeRegistry)
        try:
            for kind in ("json", "nonjson", "getter"):
                try:
                    readers.call("diagnostic_failure", kind)
                except ValueError as error:
                    assert str(error) == "the actual initialization cause"
                    assert error.code == "MODEL_START_FAILED" and error.path == "model"
                    if kind == "json":
                        assert error.details == {"reason": "structured failure", "attempts": 3}
                    else:
                        assert not hasattr(error, "details")
                    passed("actual reader preserves cause and safe fields for " + kind + " exception")
                else:
                    raise AssertionError("reader unexpectedly accepted failure")
        finally:
            readers.close()
        assert readers.status()["processes"] == []
        passed("diagnostic reader cleanup releases owned processes")

    report["status"] = "PASS"
    report["check_count"] = len(report["checks"])
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"status": "PASS", "checks": report["check_count"], "output": str(output)}))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    check(parser.parse_args().output)
