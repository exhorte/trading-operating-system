"""Reproducibility fingerprints (ADR 0047 §4)."""

from __future__ import annotations

from pathlib import Path

from trading_os.platform.engine.manifest import code_hash, config_hash, quotes_hash


def test_config_hash_ignores_key_order_but_not_values() -> None:
    assert config_hash({"fast": 10, "slow": 30}) == config_hash({"slow": 30, "fast": 10})
    assert config_hash({"fast": 10, "slow": 30}) != config_hash({"fast": 11, "slow": 30})


def test_quotes_hash_changes_with_any_price_or_time() -> None:
    base = quotes_hash([1, 2], [4000.10, 4000.20], [4000.30, 4000.40])
    assert base == quotes_hash([1, 2], [4000.10, 4000.20], [4000.30, 4000.40])
    assert base != quotes_hash([1, 3], [4000.10, 4000.20], [4000.30, 4000.40])
    assert base != quotes_hash([1, 2], [4000.10, 4000.21], [4000.30, 4000.40])


def test_code_hash_covers_names_and_contents(tmp_path: Path) -> None:
    a = tmp_path / "a.py"
    a.write_text("x = 1\n", encoding="utf-8")
    first = code_hash([a], tmp_path)
    a.write_text("x = 2\n", encoding="utf-8")
    assert code_hash([a], tmp_path) != first
    b = tmp_path / "b.py"
    a.rename(b)
    assert code_hash([b], tmp_path) != code_hash([b], tmp_path.parent)
