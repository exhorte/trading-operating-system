"""Fingerprints shared by the whole platform (docs/strategy-platform/15 §0): canonical JSON and SHA-256, nothing else.

``canonical_json`` sorts keys and uses compact separators, so an empreinte does not depend on key order or spacing; ``tree_hash`` covers
the relative path **and** the content of every file, so a rename is a change. Pure: no I/O but reading the files it is handed.
(Moved here from ``platform/engine/manifest.py`` in lot C5: governance, the artifact store and the strategy registry need them too, and
must not import the engine boundary for it.)
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any


def canonical_json(value: Any) -> str:
    if is_dataclass(value) and not isinstance(value, type):
        value = asdict(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_json(value: Any) -> str:
    return sha256_text(canonical_json(value))


def tree_hash(files: Iterable[Path], root: Path) -> str:
    """One digest for a set of files under ``root``: paths (relative, POSIX) and contents, in a stable order."""
    digest = hashlib.sha256()
    resolved_root = root.resolve()
    for path in sorted(Path(p) for p in files):
        digest.update(path.resolve().relative_to(resolved_root).as_posix().encode("utf-8") + b"\0")
        digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()
