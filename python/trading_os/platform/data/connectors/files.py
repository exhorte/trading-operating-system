"""CSV and Parquet files from the import folder (``var/imports``). Nothing outside that folder is read: the path is relative, resolved,
checked to stay inside, and a link is refused — an agent's import cannot read the core's files.

Times: ``iso`` (a zone in the text wins; naive text is read in ``timezone``), ``epoch_s|ms|ns`` (UTC by definition), ``mt5`` (the
terminal's export: ``<DATE>`` ``2024.06.03`` and ``<TIME>`` ``00:00:00.123`` in the server's zone, given as ``timezone``). In a MetaTrader
tick export a price that did not change is left blank: it is carried forward, and the rows before the first full quote are dropped.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from trading_os.platform.data.frames import schema_of
from trading_os.platform.data.models import CsvSource, DatasetImportRequest, FileSource, ParquetSource
from trading_os.shared.errors import ValidationFailed

CHUNK_ROWS = 500_000
MT5_NAMES = {
    "date": "<DATE>", "time": "<TIME>", "bid": "<BID>", "ask": "<ASK>", "open": "<OPEN>", "high": "<HIGH>", "low": "<LOW>",
    "close": "<CLOSE>", "volume": "<TICKVOL>",
}  # fmt: skip


class ImportFileUnreadable(ValidationFailed):
    code = "import_file_unreadable"


def _name(source: FileSource, canonical: str, mt5: bool) -> str:
    return source.columns.get(canonical) or (MT5_NAMES[canonical] if mt5 else canonical)


def _times(frame: pd.DataFrame, source: FileSource, time_format: str) -> pd.Series:
    try:
        if time_format == "mt5":
            date = frame[_name(source, "date", True)].astype(str)
            clock = frame[_name(source, "time", True)].astype(str)
            clock = clock.where(clock.str.contains(r"\.", regex=True), clock + ".000")
            naive = pd.to_datetime(date + " " + clock, format="%Y.%m.%d %H:%M:%S.%f")
            return naive.dt.tz_localize(source.timezone, ambiguous="raise", nonexistent="raise").dt.tz_convert("UTC")
        column = frame[_name(source, "time", False)]
        if time_format.startswith("epoch_"):
            return pd.to_datetime(column.astype("int64"), unit=time_format.removeprefix("epoch_"), utc=True)
        if pd.api.types.is_datetime64_any_dtype(column):
            parsed = column
        else:
            parsed = pd.to_datetime(column.astype(str), format="ISO8601")
        if parsed.dt.tz is None:
            parsed = parsed.dt.tz_localize(source.timezone, ambiguous="raise", nonexistent="raise")
        return parsed.dt.tz_convert("UTC")
    except KeyError as exc:
        raise ImportFileUnreadable(f"the file has no column {exc.args[0]!r} (map it with 'columns')") from exc
    except (ValueError, TypeError) as exc:  # unparseable text, an hour that does not exist or exists twice in the zone
        raise ImportFileUnreadable(f"the times could not be read as {time_format} in {source.timezone}: {exc}") from exc


def _normalise(
    frame: pd.DataFrame, request: DatasetImportRequest, source: FileSource, time_format: str, carry: dict[str, Any]
) -> pa.RecordBatch | None:
    mt5 = time_format == "mt5"
    schema = schema_of(request.kind)
    times = _times(frame, source, time_format)
    ts = times.dt.as_unit("ns").astype("int64").to_numpy()
    values: dict[str, np.ndarray] = {}
    for name in schema.names[1:]:
        column = _name(source, name, mt5)
        if column not in frame.columns:
            if name == "volume":
                values[name] = np.full(len(frame), np.nan)
                continue
            raise ImportFileUnreadable(f"the file has no column {column!r} for {name} (map it with 'columns')")
        values[name] = pd.to_numeric(frame[column], errors="coerce").to_numpy(dtype=np.float64)
    keep = np.ones(len(frame), dtype=bool)
    if mt5 and request.kind == "quotes":  # a blank price is « unchanged »: carry the last one forward
        for name in ("bid", "ask"):
            series = pd.Series(values[name])
            if carry.get(name) is not None:
                series = pd.concat([pd.Series([carry[name]]), series], ignore_index=True).ffill().iloc[1:]
            values[name] = series.ffill().to_numpy(dtype=np.float64)
            last = values[name][~np.isnan(values[name])]
            carry[name] = float(last[-1]) if last.size else carry.get(name)
        keep &= ~np.isnan(values["bid"]) & ~np.isnan(values["ask"])
    if request.start is not None:
        keep &= ts >= int(pd.Timestamp(request.start).as_unit("ns").value)
    if request.end is not None:
        keep &= ts < int(pd.Timestamp(request.end).as_unit("ns").value)
    if not keep.any():
        return None
    arrays = [pa.array(ts[keep], type=pa.int64())]
    arrays += [pa.array(values[n][keep], type=pa.float64(), from_pandas=(n == "volume")) for n in schema.names[1:]]
    return pa.RecordBatch.from_arrays(arrays, schema=schema)


def fetch_csv(request: DatasetImportRequest, source: CsvSource, path: Path) -> Iterator[pa.RecordBatch]:
    delimiter = source.delimiter or ("\t" if source.time_format == "mt5" else ",")
    carry: dict[str, Any] = {}
    try:
        reader = pd.read_csv(path, sep=delimiter, chunksize=CHUNK_ROWS, dtype=str, keep_default_na=True)
        for chunk in reader:
            batch = _normalise(chunk, request, source, source.time_format, carry)
            if batch is not None:
                yield batch
    except (pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise ImportFileUnreadable(f"{source.path} is not a readable CSV file: {exc}") from exc


def fetch_parquet(request: DatasetImportRequest, source: ParquetSource, path: Path) -> Iterator[pa.RecordBatch]:
    try:
        parquet = pq.ParquetFile(path)
    except (pa.ArrowInvalid, OSError) as exc:
        raise ImportFileUnreadable(f"{source.path} is not a readable Parquet file: {exc}") from exc
    time_column = source.columns.get("time", "time")
    if time_column not in parquet.schema_arrow.names:
        raise ImportFileUnreadable(f"the file has no column {time_column!r} (map it with 'columns')")
    is_integer = pa.types.is_integer(parquet.schema_arrow.field(time_column).type)
    for batch in parquet.iter_batches(batch_size=CHUNK_ROWS):
        normalised = _normalise(batch.to_pandas(), request, source, "epoch_ns" if is_integer else "iso", {})
        if normalised is not None:
            yield normalised
