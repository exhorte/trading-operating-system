"""``strategies register-builtin`` — the strategies of ``python/strategies/`` become versions of the registry (lot D1).

Run again on unchanged code, it changes nothing: the same code is the same version. A changed folder becomes the next version, ``DRAFT``.
The template (``_template``) is registered only when named.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from trading_os.infrastructure.database.pool import Database
from trading_os.infrastructure.storage.artifacts import ArtifactStore
from trading_os.platform.strategies.models import Registered
from trading_os.platform.strategies.registry import StrategyRegistry


async def register_builtin(
    database_url: str, *, strategies_root: Path, artifacts_root: Path, names: Sequence[str] = ()
) -> list[Registered]:
    db = Database(database_url, min_size=1, max_size=2)
    await db.open()
    try:
        registry = StrategyRegistry(db, ArtifactStore(artifacts_root))
        return await registry.register_builtin(strategies_root, tuple(names))
    finally:
        await db.close()


def render(done: Sequence[Registered]) -> list[str]:
    if not done:
        return [
            "no strategy folder to register (the template is registered only when named: register-builtin _template)"
        ]
    return [
        f"{r.strategy_id} v{r.version.version_no} {r.version.version_id} — "
        f"{'registered' if r.created else 'already registered, unchanged'} — code {r.version.code_sha256[:12]} — "
        f"{r.version.status.value}"
        for r in done
    ]
