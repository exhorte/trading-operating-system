"""Reproducibility fingerprints (ADR 0047 §4): a result that cannot be replayed identically is not a result.

Pure: canonical JSON and SHA-256 only. ``config_hash`` does not depend on key order; ``quotes_hash`` covers timestamps, bids and asks
exactly as the engine receives them; ``code_hash`` covers file paths and contents, so a rename is a change.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any


def canonical_json(value: Any) -> str:
    if is_dataclass(value) and not isinstance(value, type):
        value = asdict(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def config_hash(config: Any) -> str:
    return sha256_text(canonical_json(config))


def quotes_hash(ts_ns: Sequence[int], bids: Sequence[float], asks: Sequence[float]) -> str:
    if not len(ts_ns) == len(bids) == len(asks):
        raise ValueError("timestamps, bids and asks must have the same length")
    digest = hashlib.sha256()
    for t, b, a in zip(ts_ns, bids, asks, strict=True):
        digest.update(f"{int(t)}|{float(b)!r}|{float(a)!r}\n".encode("ascii"))
    return digest.hexdigest()


def code_hash(files: Iterable[Path], root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(Path(p) for p in files):
        digest.update(path.resolve().relative_to(root.resolve()).as_posix().encode("utf-8") + b"\0")
        digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def manifest_hash(manifest: Mapping[str, Any]) -> str:
    return sha256_text(canonical_json(dict(manifest)))
