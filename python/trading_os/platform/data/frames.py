"""The normalised form of research data, and its fingerprint (15 §1.5, 16 §7).

* quotes: ``ts`` (int64, UTC nanoseconds), ``bid``, ``ask`` (float64);
* bars: ``ts`` (the bar's open, UTC ns), ``open``, ``high``, ``low``, ``close``, ``volume`` (float64; volume may be null).

The content fingerprint of quotes is computed exactly as ``platform/engine/manifest.quotes_hash``: a run's manifest and the dataset it
read carry the same ``contentSha256``.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable

import pyarrow as pa

from trading_os.platform.data.models import DataKind

QUOTES = pa.schema([("ts", pa.int64()), ("bid", pa.float64()), ("ask", pa.float64())])
BARS = pa.schema(
    [("ts", pa.int64()), ("open", pa.float64()), ("high", pa.float64()), ("low", pa.float64()),
     ("close", pa.float64()), ("volume", pa.float64())]
)  # fmt: skip
SCHEMAS: dict[str, pa.Schema] = {"quotes": QUOTES, "bars": BARS}
VALUE_COLUMNS: dict[str, tuple[str, ...]] = {k: tuple(s.names[1:]) for k, s in SCHEMAS.items()}


def schema_of(kind: DataKind) -> pa.Schema:
    return SCHEMAS[kind]


def empty(kind: DataKind) -> pa.Table:
    return schema_of(kind).empty_table()


class ContentHasher:
    """Streaming fingerprint of the rows, in order: ``ts|v1|v2…`` with each value written as Python's ``repr`` of the float."""

    def __init__(self, kind: DataKind) -> None:
        self.kind = kind
        self._digest = hashlib.sha256()

    def update(self, batch: pa.RecordBatch | pa.Table) -> None:
        columns = [batch.column(name).to_pylist() for name in schema_of(self.kind).names]
        lines = []
        for row in zip(*columns, strict=True):
            ts, *values = row
            lines.append(f"{int(ts)}|" + "|".join("" if v is None else repr(float(v)) for v in values) + "\n")
        self._digest.update("".join(lines).encode("ascii"))

    def hexdigest(self) -> str:
        return self._digest.hexdigest()


def content_sha256(kind: DataKind, batches: Iterable[pa.RecordBatch | pa.Table]) -> str:
    hasher = ContentHasher(kind)
    for batch in batches:
        hasher.update(batch)
    return hasher.hexdigest()
