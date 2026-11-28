"""Bounded optional exception data that cannot replace the original failure."""
from __future__ import annotations

from dataclasses import dataclass
import json
import math


class _DiagnosticBudget:
    """Copy JSON-native values while bounding traversal and retained data."""
    def __init__(self):
        self.nodes = 0
        self.string_bytes = 0
        self.active = set()

    def string(self, value):
        if len(value) > 65536:
            raise ValueError("Diagnostic string is too large")
        self.string_bytes += len(value.encode("utf-8"))
        if self.string_bytes > 65536:
            raise ValueError("Diagnostic strings exceed the byte budget")
        return value

    def copy(self, value, depth=0):
        self.nodes += 1
        if depth > 8 or self.nodes > 2048:
            raise ValueError("Diagnostic structure exceeds its traversal budget")
        kind = type(value)
        if value is None or kind is bool:
            return value
        if kind is str:
            return self.string(value)
        if kind is int:
            if value.bit_length() > 4096:
                raise ValueError("Diagnostic integer is too large")
            return value
        if kind is float:
            if not math.isfinite(value):
                raise ValueError("Diagnostic number is not finite")
            return value
        if kind not in (dict, list):
            raise ValueError("Diagnostic value is not JSON-native")
        identity = id(value)
        if identity in self.active:
            raise ValueError("Diagnostic structure contains a cycle")
        self.active.add(identity)
        try:
            if kind is list:
                return [self.copy(child, depth + 1) for child in value]
            result = {}
            for key, child in value.items():
                if type(key) is not str:
                    raise ValueError("Diagnostic object keys must be strings")
                result[self.string(key)] = self.copy(child, depth + 1)
            return result
        finally:
            self.active.remove(identity)


@dataclass(frozen=True)
class FailureDiagnostics:
    """Safe code/path/details only; callers retain their original error message."""
    serialized: str

    @classmethod
    def capture(cls, error):
        result = {}
        for name in ("code", "path", "details"):
            try:
                value = getattr(error, name, None)
                if value is None:
                    continue
                if name in ("code", "path") and (type(value) is not str or len(value) > 4096):
                    continue
                copied = _DiagnosticBudget().copy(value)
                encoded = json.dumps(copied, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
                if len(encoded.encode("utf-8")) > 128 * 1024:
                    continue
                result[name] = copied
            except BaseException:
                # Even a broken property, recursive value or custom object's
                # behavior is secondary to the failure already being handled.
                continue
        return cls(json.dumps(result, ensure_ascii=True, allow_nan=False, separators=(",", ":")))

    def to_record(self):
        return json.loads(self.serialized)
