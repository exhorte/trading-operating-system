"""The Data Center's SQL on ``research.dataset``, ``dataset_partition`` and ``dataset_status`` (migrations 0007, 0008). Arrow-free.

A dataset's status is the latest row of its history, ``ACTIVE`` when it has none. A dataset is written by a research worker (its role
inserts datasets); the status history and the partitions are the owning role's (a person's gestures, through the core).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, LiteralString

from trading_os.infrastructure.database.pool import Database, Row, jsonb
from trading_os.platform.data.models import DatasetView, Partition

_COLUMNS: LiteralString = (
    "d.dataset_id, d.name, d.symbol, d.kind, d.source, d.source_detail, d.timezone, d.row_count, d.first_ts, d.last_ts,"
    " d.content_sha256, d.catalog_path, d.quality, d.synthetic, d.created_at,"
    " coalesce((SELECT s.status FROM research.dataset_status s WHERE s.dataset_id = d.dataset_id"
    " ORDER BY s.status_id DESC LIMIT 1), 'ACTIVE') AS status"
)


class DatasetRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    async def _view(self, row: Row) -> DatasetView:
        return DatasetView.model_validate({**row, "partitions": await self.partitions(row["dataset_id"])})

    async def find_same(self, symbol: str, kind: str, content_sha256: str) -> str | None:
        value = await self.db.fetch_value(
            "SELECT dataset_id FROM research.dataset WHERE symbol = %s AND kind = %s AND content_sha256 = %s"
            " ORDER BY created_at LIMIT 1",
            (symbol, kind, content_sha256),
        )
        return None if value is None else str(value)

    async def insert(self, values: dict[str, Any]) -> None:
        await self.db.execute(
            "INSERT INTO research.dataset (dataset_id, name, symbol, kind, source, source_detail, timezone, row_count, first_ts,"
            " last_ts, content_sha256, catalog_path, quality, synthetic) VALUES (%(dataset_id)s, %(name)s, %(symbol)s, %(kind)s,"
            " %(source)s, %(source_detail)s, %(timezone)s, %(row_count)s, %(first_ts)s, %(last_ts)s, %(content_sha256)s,"
            " %(catalog_path)s, %(quality)s, %(synthetic)s)",
            {**values, "source_detail": jsonb(values["source_detail"]), "quality": jsonb(values["quality"])},
        )

    async def datasets(self) -> list[DatasetView]:
        rows = await self.db.fetch_all("SELECT " + _COLUMNS + " FROM research.dataset d ORDER BY d.created_at DESC")
        return [await self._view(r) for r in rows]

    async def dataset(self, dataset_id: str) -> DatasetView | None:
        row = await self.db.fetch_one(
            "SELECT " + _COLUMNS + " FROM research.dataset d WHERE d.dataset_id = %s", (dataset_id,)
        )
        return None if row is None else await self._view(row)

    async def partitions(self, dataset_id: str) -> list[Partition]:
        rows = await self.db.fetch_all(
            "SELECT partition, start_ts AS start, end_ts AS end FROM research.dataset_partition WHERE dataset_id = %s"
            " ORDER BY research.partition_rank(partition)",
            (dataset_id,),
        )
        return [Partition.model_validate(r) for r in rows]

    async def insert_partitions(self, dataset_id: str, windows: list[tuple[str, datetime, datetime]]) -> None:
        async with self.db.transaction() as conn:
            for name, start, end in windows:
                await conn.execute(
                    "INSERT INTO research.dataset_partition (dataset_id, partition, start_ts, end_ts) VALUES (%s, %s, %s, %s)",
                    (dataset_id, name, start, end),
                )

    async def insert_status(self, dataset_id: str, status: str, actor_kind: str, actor: str, reason: str) -> None:
        await self.db.execute(
            "INSERT INTO research.dataset_status (dataset_id, status, actor_kind, actor, reason) VALUES (%s, %s, %s, %s, %s)",
            (dataset_id, status, actor_kind, actor, reason),
        )

    async def active_runs(self, dataset_id: str) -> int:
        value = await self.db.fetch_value(
            "SELECT count(*) FROM research.backtest_run WHERE dataset_id = %s AND status IN ('queued', 'running')",
            (dataset_id,),
        )
        return int(value or 0)
