"""Reproducibility fingerprints (ADR 0047 §4): a result that cannot be replayed identically is not a result.

Pure: canonical JSON and SHA-256 only. ``config_hash`` does not depend on key order; ``quotes_hash`` covers timestamps, bids and asks
exactly as the engine receives them; ``code_hash`` covers file paths and contents, so a rename is a change.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from trading_os.shared.hashing import canonical_json, sha256_text, tree_hash

__all__ = ["canonical_json", "code_hash", "config_hash", "manifest_hash", "quotes_hash", "sha256_text"]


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
    return tree_hash(files, root)


def manifest_hash(manifest: Mapping[str, Any]) -> str:
    return sha256_text(canonical_json(dict(manifest)))
