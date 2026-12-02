"""14 §6: a strategy in ``python/strategies/`` imports from ``trading_os`` only the SDK (``trading_os.platform.sdk``).

A strategy depends on the SDK and on NautilusTrader, nothing else of the platform: it cannot reach the database, the core, the broker or
the risk engine's internals, and every strategy folder stays an artefact that can be hashed, versioned and moved.
"""

from __future__ import annotations

import ast
from pathlib import Path

STRATEGIES = Path(__file__).resolve().parents[2] / "strategies"
ALLOWED = ("trading_os.platform.sdk",)


def imported_modules(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.append(node.module)
    return names


def test_strategies_import_only_the_sdk_from_trading_os() -> None:
    files = sorted(p for p in STRATEGIES.rglob("*.py") if "__pycache__" not in p.parts)
    assert files, "no strategy found: the rule would pass by default"
    offenders = [
        f"{p.relative_to(STRATEGIES).as_posix()}: {m}"
        for p in files
        for m in imported_modules(p)
        if (m == "trading_os" or m.startswith("trading_os.")) and not m.startswith(ALLOWED)
    ]
    assert not offenders, offenders
