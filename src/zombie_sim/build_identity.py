"""Executable package identity captured before loading implementation modules."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


def current_build_digest():
    root = Path(__file__).parent
    sources = {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
               for path in sorted(root.rglob("*.py"))}
    encoded = json.dumps(sources, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


# __init__ imports this before any lazy public facade or submodule is loaded.
LOADED_BUILD_DIGEST = current_build_digest()
