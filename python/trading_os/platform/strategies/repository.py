"""The registry's SQL on ``research.strategy*`` (migration 0007). Every statement runs under the caller's database role: an agent's request
runs under ``tradingos_agent`` (``acting_as``, set by the API), so the row-level rules of 0007 and 0008 apply to it — the code's checks
come first, the database's are the floor.
"""

from __future__ import annotations

from typing import Any, LiteralString

from psycopg import AsyncConnection
from psycopg.rows import DictRow

from trading_os.infrastructure.database.pool import Database, Row, jsonb
from trading_os.platform.strategies.models import (
    StatusEntry,
    Strategy,
    StrategyConfig,
    StrategySummary,
    StrategyVersionStatus,
    StrategyVersionSummary,
    StrategyVersionView,
)

Conn = AsyncConnection[DictRow]

_VERSION_COLUMNS: LiteralString = (
    "v.version_id, v.strategy_id, v.version_no, v.parent_version_id, v.author_kind, v.author, v.code_sha256,"
    " v.dependencies_sha256, v.artifact_path, v.created_at, c.status"
)
_VERSIONS: LiteralString = (
    "SELECT " + _VERSION_COLUMNS + " FROM research.strategy_version v"
    " JOIN research.strategy_version_current c USING (version_id)"
)
_STRATEGY_COLUMNS: LiteralString = "strategy_id, name, description, author, origin_kind, origin_ref, framework, license_spdx, license_status, created_at"


def _version(row: Row) -> StrategyVersionSummary:
    return StrategyVersionSummary.model_validate({k: row[k] for k in StrategyVersionSummary.model_fields})


def _strategy(row: Row) -> Strategy:
    return Strategy.model_validate({k: row[k] for k in Strategy.model_fields})


class StrategyRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    # ------------------------------------------------------------------------------------------ writes (inside a transaction)
    @staticmethod
    async def lock_strategy(conn: Conn, strategy_id: str) -> None:
        """Two registrations of one strategy run one after the other: the version number and « same code = same version » hold."""
        await conn.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended('research.strategy:' || %s, 0))", (strategy_id,)
        )

    @staticmethod
    async def ensure_strategy(conn: Conn, values: dict[str, Any]) -> None:
        await conn.execute(
            "INSERT INTO research.strategy (strategy_id, name, description, author, origin_kind, origin_ref, framework,"
            " license_spdx, license_status) VALUES (%(strategy_id)s, %(name)s, %(description)s, %(author)s, %(origin_kind)s,"
            " %(origin_ref)s, %(framework)s, %(license_spdx)s, %(license_status)s) ON CONFLICT (strategy_id) DO NOTHING",
            values,
        )

    @staticmethod
    async def version_with_code(conn: Conn, strategy_id: str, code_sha256: str) -> str | None:
        cursor = await conn.execute(
            "SELECT version_id FROM research.strategy_version WHERE strategy_id = %s AND code_sha256 = %s"
            " ORDER BY version_no LIMIT 1",
            (strategy_id, code_sha256),
        )
        row = await cursor.fetchone()
        return None if row is None else str(row["version_id"])

    @staticmethod
    async def next_version_no(conn: Conn, strategy_id: str) -> int:
        cursor = await conn.execute(
            "SELECT coalesce(max(version_no), 0) + 1 AS n FROM research.strategy_version WHERE strategy_id = %s",
            (strategy_id,),
        )
        row = await cursor.fetchone()
        assert row is not None
        return int(row["n"])

    @staticmethod
    async def insert_version(conn: Conn, values: dict[str, Any]) -> None:
        await conn.execute(
            "INSERT INTO research.strategy_version (version_id, strategy_id, version_no, parent_version_id, author_kind, author,"
            " code_sha256, dependencies_sha256, param_schema, manifest, artifact_path) VALUES (%(version_id)s, %(strategy_id)s,"
            " %(version_no)s, %(parent_version_id)s, %(author_kind)s, %(author)s, %(code_sha256)s, %(dependencies_sha256)s,"
            " %(param_schema)s, %(manifest)s, %(artifact_path)s)",
            {**values, "param_schema": jsonb(values["param_schema"]), "manifest": jsonb(values["manifest"])},
        )

    @staticmethod
    async def insert_status(
        conn: Conn, version_id: str, status: StrategyVersionStatus, actor_kind: str, actor: str, note: str
    ) -> None:
        await conn.execute(
            "INSERT INTO research.strategy_version_status (version_id, status, actor_kind, actor, note)"
            " VALUES (%s, %s, %s, %s, %s)",
            (version_id, status.value, actor_kind, actor, note),
        )

    @staticmethod
    async def current_status(conn: Conn, version_id: str, *, lock: bool = False) -> StrategyVersionStatus | None:
        if lock:  # the history of one version is appended one writer at a time
            await conn.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended('research.strategy_version:' || %s, 0))", (version_id,)
            )
        cursor = await conn.execute(
            "SELECT status FROM research.strategy_version_current WHERE version_id = %s", (version_id,)
        )
        row = await cursor.fetchone()
        return None if row is None else StrategyVersionStatus(row["status"])

    @staticmethod
    async def insert_config(conn: Conn, values: dict[str, Any]) -> None:
        await conn.execute(
            "INSERT INTO research.strategy_config (config_id, version_id, params, config_sha256, label, author_kind, author)"
            " VALUES (%(config_id)s, %(version_id)s, %(params)s, %(config_sha256)s, %(label)s, %(author_kind)s, %(author)s)"
            " ON CONFLICT (version_id, config_sha256) DO NOTHING",
            {**values, "params": jsonb(values["params"])},
        )

    # ------------------------------------------------------------------------------------------ reads
    async def strategies(self) -> list[StrategySummary]:
        rows = await self.db.fetch_all("SELECT " + _STRATEGY_COLUMNS + " FROM research.strategy ORDER BY strategy_id")
        latest = {
            r["strategy_id"]: _version(r)
            for r in await self.db.fetch_all(
                "SELECT DISTINCT ON (v.strategy_id) " + _VERSION_COLUMNS + " FROM research.strategy_version v"
                " JOIN research.strategy_version_current c USING (version_id) ORDER BY v.strategy_id, v.version_no DESC"
            )
        }
        return [StrategySummary(**_strategy(r).model_dump(), latest_version=latest.get(r["strategy_id"])) for r in rows]

    async def strategy(self, strategy_id: str) -> Strategy | None:
        row = await self.db.fetch_one(
            "SELECT " + _STRATEGY_COLUMNS + " FROM research.strategy WHERE strategy_id = %s", (strategy_id,)
        )
        return None if row is None else _strategy(row)

    async def versions(self, strategy_id: str) -> list[StrategyVersionSummary]:
        rows = await self.db.fetch_all(
            _VERSIONS + " WHERE v.strategy_id = %s ORDER BY v.version_no DESC", (strategy_id,)
        )
        return [_version(r) for r in rows]

    async def version(self, version_id: str) -> StrategyVersionView | None:
        row = await self.db.fetch_one(
            "SELECT " + _VERSION_COLUMNS + ", v.manifest, v.param_schema FROM research.strategy_version v"
            " JOIN research.strategy_version_current c USING (version_id) WHERE v.version_id = %s",
            (version_id,),
        )
        if row is None:
            return None
        history = await self.db.fetch_all(
            "SELECT status, actor_kind, actor, note, recorded_at FROM research.strategy_version_status"
            " WHERE version_id = %s ORDER BY status_id",
            (version_id,),
        )
        return StrategyVersionView(
            **_version(row).model_dump(),
            manifest=row["manifest"],
            param_schema=row["param_schema"],
            history=[StatusEntry.model_validate(h) for h in history],
        )

    async def configs(self, version_id: str) -> list[StrategyConfig]:
        rows = await self.db.fetch_all(
            "SELECT config_id, version_id, params, config_sha256, label, author_kind, author, created_at"
            " FROM research.strategy_config WHERE version_id = %s ORDER BY created_at, config_id",
            (version_id,),
        )
        return [StrategyConfig.model_validate(r) for r in rows]

    async def config_by_sha(self, version_id: str, config_sha256: str) -> StrategyConfig | None:
        row = await self.db.fetch_one(
            "SELECT config_id, version_id, params, config_sha256, label, author_kind, author, created_at"
            " FROM research.strategy_config WHERE version_id = %s AND config_sha256 = %s",
            (version_id, config_sha256),
        )
        return None if row is None else StrategyConfig.model_validate(row)
