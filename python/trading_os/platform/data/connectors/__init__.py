"""Connectors: each turns a source into normalised Arrow batches (``frames``), in the source's own order — sorting would hide what the
quality check must see. ``mt5`` is a later part of lot E1 (it needs an open MetaTrader and the core's terminal worker)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pyarrow as pa

from trading_os.platform.data.connectors.files import fetch_csv, fetch_parquet
from trading_os.platform.data.connectors.synthetic import fetch_synthetic
from trading_os.platform.data.models import CsvSource, DatasetImportRequest, ParquetSource, SyntheticSource
from trading_os.platform.data.paths import resolve_import_path
from trading_os.platform.data.sessions import DEFAULT_CALENDAR, MarketCalendar
from trading_os.shared.errors import ValidationFailed

__all__ = ["fetch"]


def fetch(
    request: DatasetImportRequest, *, imports_root: Path, calendar: MarketCalendar = DEFAULT_CALENDAR
) -> Iterator[pa.RecordBatch]:
    source = request.source
    if isinstance(source, SyntheticSource):
        return fetch_synthetic(request, source, calendar)
    if isinstance(source, CsvSource):
        return fetch_csv(request, source, resolve_import_path(imports_root, source.path))
    if isinstance(source, ParquetSource):
        return fetch_parquet(request, source, resolve_import_path(imports_root, source.path))
    raise ValidationFailed(f"no connector for {source.source!r} yet", code="source_not_supported")
