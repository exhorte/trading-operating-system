"""What the Data Center accepts and returns (15 §1.5, §6.3), in camelCase like the rest of the API. Engine-free and Arrow-free."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel

DataKind = Literal["quotes", "bars"]
SourceKind = Literal["synthetic", "csv", "parquet", "mt5"]
Verdict = Literal["pass", "warn", "fail"]
PartitionName = Literal["TRAIN", "VALIDATION", "FINAL_TEST"]
DatasetStatus = Literal["ACTIVE", "ARCHIVED"]

TIMEFRAME_SECONDS: dict[str, int] = {
    "M1": 60,
    "M5": 300,
    "M15": 900,
    "M30": 1800,
    "H1": 3600,
    "H4": 14_400,
    "D1": 86_400,
}
_SYMBOL = re.compile(r"^[A-Z0-9]{3,12}$")
_RELATIVE = re.compile(r"^(?![A-Za-z]:)(?![/\\])(?!.*\.\.)[\w ./\\-]{1,240}$")


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True)


class _Request(_Model):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True, extra="forbid")


# ----- sources ---------------------------------------------------------------------------------------------------------------------
class SyntheticSource(_Request):
    """A seeded random walk, only while the market is open. Marked synthetic, never evidence."""

    source: Literal["synthetic"] = "synthetic"
    seed: int = Field(ge=0)
    start_price: float = Field(default=2300.0, gt=0)
    volatility: float = Field(
        default=0.05, gt=0, le=10, description="standard deviation of a one-second move, in price units"
    )
    mean_interval_ms: int = Field(default=1000, ge=50, le=60_000, description="mean time between two quotes")
    spread: float = Field(default=0.2, gt=0, le=50, description="mean spread, in price units")


class FileSource(_Request):
    path: str = Field(description="relative to the import folder (var/imports); never absolute, never going up")
    timezone: str = Field(default="UTC", description="the zone of naive timestamps in the file (an IANA name)")
    columns: dict[str, str] = Field(
        default_factory=dict,
        description="canonical name → the file's column, for the ones that differ (time, bid, ask, open, high, low, close, volume)",
    )

    @field_validator("path")
    @classmethod
    def _relative(cls, value: str) -> str:
        if not _RELATIVE.match(value):
            raise ValueError("a path relative to the import folder: no drive, no leading slash, no '..'")
        return value


class CsvSource(FileSource):
    source: Literal["csv"] = "csv"
    time_format: Literal["iso", "epoch_s", "epoch_ms", "epoch_ns", "mt5"] = Field(
        default="iso", description="mt5: the terminal's export, <DATE> and <TIME> columns, 2024.06.03 and 00:00:00.123"
    )
    delimiter: str | None = Field(default=None, max_length=1, description="default: tab for mt5, comma otherwise")


class ParquetSource(FileSource):
    source: Literal["parquet"] = "parquet"


Source = Annotated[SyntheticSource | CsvSource | ParquetSource, Field(discriminator="source")]


# ----- an import -------------------------------------------------------------------------------------------------------------------
class DatasetImportRequest(_Request):
    name: str = Field(min_length=1, max_length=120)
    symbol: str = Field(description="a platform symbol: XAUUSD, never a broker's suffixed name")
    kind: DataKind
    timeframe: str | None = Field(default=None, description="bars only: M1, M5, M15, M30, H1, H4, D1")
    start: datetime | None = Field(default=None, description="inclusive, UTC; required for synthetic data")
    end: datetime | None = Field(default=None, description="exclusive, UTC; required for synthetic data")
    source: Source

    @field_validator("symbol")
    @classmethod
    def _symbol(cls, value: str) -> str:
        if not _SYMBOL.match(value):
            raise ValueError("a platform symbol: upper-case letters and digits, no broker suffix")
        return value

    @model_validator(mode="after")
    def _coherent(self) -> DatasetImportRequest:
        if self.kind == "bars" and self.timeframe not in TIMEFRAME_SECONDS:
            raise ValueError(f"bars need a timeframe among {sorted(TIMEFRAME_SECONDS)}")
        if self.kind == "quotes" and self.timeframe is not None:
            raise ValueError("quotes have no timeframe")
        for bound in (self.start, self.end):
            if bound is not None and bound.tzinfo is None:
                raise ValueError("start and end carry a time zone (UTC)")
        if self.start is not None and self.end is not None and self.end <= self.start:
            raise ValueError("end comes after start")
        if self.source.source == "synthetic" and (self.start is None or self.end is None):
            raise ValueError("synthetic data needs a start and an end")
        return self

    @property
    def synthetic(self) -> bool:
        return self.source.source == "synthetic"


class ImportAccepted(_Model):
    job_id: str
    status: str


class ImportJob(_Model):
    """An import as the queue sees it: queued, leased, succeeded (with its result), failed or dead (with its error)."""

    job_id: str
    status: str
    attempts: int
    max_attempts: int
    progress: dict[str, Any]
    result: ImportResult | None
    error: dict[str, Any] | None
    created_at: datetime
    finished_at: datetime | None


# ----- quality ---------------------------------------------------------------------------------------------------------------------
class QualityIssue(_Model):
    check: str
    count: int
    severity: Literal["warn", "fail"]
    examples: list[str] = Field(default_factory=list, description="the first few, as UTC times")


class QualityReport(_Model):
    verdict: Verdict
    rows: int
    first_ts: datetime | None
    last_ts: datetime | None
    issues: list[QualityIssue]
    thresholds: dict[str, Any] = Field(description="what the checks counted against")
    not_checked: list[str] = Field(description="what this report cannot say")


class ImportResult(_Model):
    """The result of a ``data.import`` job: a dataset (new or already there), or a quality failure and no dataset."""

    dataset_id: str | None
    created: bool
    verdict: Verdict
    report: QualityReport


# ----- datasets --------------------------------------------------------------------------------------------------------------------
class TimeWindow(_Request):
    start: datetime
    end: datetime

    @model_validator(mode="after")
    def _order(self) -> TimeWindow:
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError("start and end carry a time zone (UTC)")
        if self.end <= self.start:
            raise ValueError("end comes after start")
        return self


class Partition(_Model):
    partition: PartitionName
    start: datetime
    end: datetime


class DatasetView(_Model):
    dataset_id: str
    name: str
    symbol: str
    kind: str
    source: str
    source_detail: dict[str, Any]
    timezone: str
    row_count: int
    first_ts: datetime | None
    last_ts: datetime | None
    content_sha256: str
    catalog_path: str
    quality: dict[str, Any]
    synthetic: bool
    created_at: datetime
    status: DatasetStatus
    partitions: list[Partition]


class PartitionsRequest(_Request):
    train: TimeWindow
    validation: TimeWindow
    final_test: TimeWindow


class ArchiveRequest(_Request):
    reason: str = Field(min_length=1, max_length=500)


class SourceDescription(_Model):
    source: SourceKind
    available: bool
    detail: str
    files: list[str] = Field(default_factory=list)


class PreviewRow(_Model):
    ts: datetime
    values: dict[str, float | None]


class Preview(_Model):
    dataset_id: str
    kind: str
    rows: list[PreviewRow]
    truncated: bool
