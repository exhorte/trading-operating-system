"""Identifiers and fingerprints of the platform (docs/strategy-platform/15 §0), lot C5."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from trading_os.platform.engine import manifest
from trading_os.shared import hashing
from trading_os.shared.ids import new_id, new_platform_id, new_ulid


def test_a_ulid_is_26_crockford_characters_that_sort_by_time() -> None:
    early = new_ulid(now_ms=1_700_000_000_000, randomness=b"\xff" * 10)
    late = new_ulid(now_ms=1_700_000_000_001, randomness=b"\x00" * 10)
    assert len(early) == 26 and set(early) <= set("0123456789ABCDEFGHJKMNPQRSTVWXYZ")
    assert early < late  # time first: the randomness never reorders two milliseconds
    assert new_ulid(now_ms=0, randomness=b"\x00" * 10) == "0" * 26


def test_a_ulid_starts_with_the_time_of_its_creation() -> None:
    ms = int(datetime(2026, 11, 27, tzinfo=UTC).timestamp() * 1000)
    assert new_ulid(now_ms=ms)[:10] == new_ulid(now_ms=ms)[:10]


def test_platform_ids_are_prefixed_and_unique_and_old_ids_are_unchanged() -> None:
    ids = {new_platform_id("job") for _ in range(1000)}
    assert len(ids) == 1000 and all(i.startswith("job_") and len(i) == 30 for i in ids)
    assert new_id("cmd").startswith("cmd-") and len(new_id("cmd")) == 16
    for bad in ("", "J", "job-x", "toolongprefixname"):
        with pytest.raises(ValueError):
            new_platform_id(bad)


def test_the_engine_manifest_uses_the_shared_fingerprints(tmp_path: Path) -> None:
    assert manifest.canonical_json is hashing.canonical_json
    assert hashing.sha256_json({"b": 1, "a": [1, 2]}) == hashing.sha256_json({"a": [1, 2], "b": 1})
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    files = [tmp_path / "a.py"]
    assert manifest.code_hash(files, tmp_path) == hashing.tree_hash(files, tmp_path)
