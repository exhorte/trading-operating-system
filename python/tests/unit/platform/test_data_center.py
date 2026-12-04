"""The Data Center without a database (lot E1): the market calendar, the connectors, the quality check, the fingerprint, the catalog."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from trading_os.platform.data.catalog import Catalog, DiskQuotaExceeded
from trading_os.platform.data.connectors import fetch
from trading_os.platform.data.connectors.files import ImportFileUnreadable
from trading_os.platform.data.frames import QUOTES, content_sha256
from trading_os.platform.data.models import DatasetImportRequest
from trading_os.platform.data.paths import ImportFileRefused, resolve_import_path
from trading_os.platform.data.quality import QualityChecker
from trading_os.platform.data.sessions import DEFAULT_CALENDAR, to_ns
from trading_os.platform.engine.manifest import quotes_hash
from trading_os.shared.errors import NotFound

# Week of 2026-11-16 (New York on standard time: UTC-5). Friday 17:00 NY = 22:00 UTC; Sunday 18:00 NY = 23:00 UTC.
MONDAY = datetime(2026, 11, 16, tzinfo=UTC)


def utc(day: int, hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2026, 11, day, hour, minute, second, tzinfo=UTC)


def synthetic(kind: str = "quotes", seed: int = 7, days: float = 1.0, **extra: Any) -> DatasetImportRequest:
    return DatasetImportRequest.model_validate(
        {"name": "synthetic", "symbol": "XAUUSD", "kind": kind, "start": MONDAY, "end": MONDAY + timedelta(days=days),
         "source": {"source": "synthetic", "seed": seed, **extra}, **({"timeframe": "M5"} if kind == "bars" else {})}
    )  # fmt: skip


def quotes(rows: list[tuple[datetime, float, float]]) -> pa.RecordBatch:
    return pa.RecordBatch.from_arrays(
        [
            pa.array([to_ns(t) for t, _, _ in rows], pa.int64()),
            pa.array([b for _, b, _ in rows]),
            pa.array([a for _, _, a in rows]),
        ],
        schema=QUOTES,
    )


def check(rows: list[tuple[datetime, float, float]], **options: Any) -> dict[str, int]:
    checker = QualityChecker("quotes", **options)
    checker.update(quotes(rows))
    report = checker.report()
    return {i.check: i.count for i in report.issues} | {"verdict": report.verdict}  # type: ignore[dict-item]


# ----- the market calendar ---------------------------------------------------------------------------------------------------------
def test_the_calendar_closes_for_the_weekend_and_the_daily_rollover_in_new_york_time() -> None:
    closures = list(DEFAULT_CALENDAR.closures(utc(16, 0), utc(23, 0)))
    assert closures[0] == (utc(16, 22), utc(16, 23))  # Monday's rollover, 17:00 → 18:00 New York
    assert (utc(20, 22), utc(22, 23)) in closures  # Friday 17:00 → Sunday 18:00
    assert not DEFAULT_CALENDAR.is_open(utc(21, 12)) and DEFAULT_CALENDAR.is_open(utc(18, 12))
    summer = list(DEFAULT_CALENDAR.closures(datetime(2026, 7, 6, tzinfo=UTC), datetime(2026, 7, 7, tzinfo=UTC)))
    assert summer[0][0] == datetime(2026, 7, 6, 21, tzinfo=UTC)  # daylight saving: 17:00 New York = 21:00 UTC


# ----- synthetic data --------------------------------------------------------------------------------------------------------------
def test_synthetic_quotes_are_reproducible_only_while_open_and_of_good_quality(tmp_path: Path) -> None:
    def run(seed: int) -> tuple[str, Any]:
        batches = list(fetch(synthetic(seed=seed), imports_root=tmp_path))
        checker = QualityChecker("quotes")
        for b in batches:
            checker.update(b)
        return content_sha256("quotes", batches), checker.report()

    first, report = run(7)
    assert run(7)[0] == first and run(8)[0] != first
    assert report.verdict == "pass", report.issues
    assert 60_000 < report.rows < 100_000  # one quote a second on average, 23 open hours
    assert report.first_ts >= MONDAY and report.last_ts < MONDAY + timedelta(days=1)
    batches = list(fetch(synthetic(days=7), imports_root=tmp_path))
    ts = pa.concat_arrays([b.column("ts") for b in batches]).to_pylist()
    assert not any(to_ns(utc(16, 22)) <= t < to_ns(utc(16, 23)) for t in ts)  # nothing during the rollover...
    assert not any(to_ns(utc(20, 22)) <= t < to_ns(utc(22, 23)) for t in ts)  # ...nor in the weekend


def test_synthetic_bars_are_coherent(tmp_path: Path) -> None:
    checker = QualityChecker("bars", timeframe_seconds=300)
    for batch in fetch(synthetic(kind="bars", days=3), imports_root=tmp_path):
        checker.update(batch)
    report = checker.report()
    assert report.verdict == "pass", report.issues and report.rows > 700


# ----- quality -------------------------------------------------------------------------------------------------------------------
def test_time_going_backwards_and_crossed_quotes_fail_duplicates_and_spikes_warn() -> None:
    t = utc(17, 10)
    assert check([(t, 1.0, 1.1), (t - timedelta(seconds=1), 1.0, 1.1)])["verdict"] == "fail"
    crossed = check([(t, 1.2, 1.1)])
    assert crossed["crossed_quote"] == 1 and crossed["verdict"] == "fail"
    assert check([(t, -1.0, 1.0)])["bad_price"] == 1
    duplicate = check([(t, 1.0, 1.1), (t, 1.0, 1.1)])
    assert duplicate == {"duplicate_time": 1, "verdict": "warn"}
    rows = [(t + timedelta(seconds=i), 100.0, 100.1) for i in range(200)] + [(t + timedelta(seconds=201), 100.0, 105.0)]
    assert check(rows)["spread_spike"] == 1
    assert QualityChecker("quotes").report().verdict == "fail"  # empty


def test_a_pause_across_a_closure_is_the_markets_a_pause_in_the_open_market_is_a_gap() -> None:
    weekend = check([(utc(20, 21, 59), 1.0, 1.1), (utc(22, 23, 0, 1), 1.0, 1.1)])
    assert weekend == {"verdict": "pass"}
    hole = check([(utc(18, 10), 1.0, 1.1), (utc(18, 11), 1.0, 1.1)])
    assert hole == {"gap": 1, "verdict": "warn"}
    closed = check([(utc(21, 12), 1.0, 1.1)])
    assert closed == {"closed_market_data": 1, "verdict": "warn"}


def test_the_fingerprint_of_quotes_is_the_engines() -> None:
    rows = [(utc(17, 10, 0, s), 2300.0 + s / 10, 2300.25 + s / 10) for s in range(30)]
    batch = quotes(rows)
    expected = quotes_hash([to_ns(t) for t, _, _ in rows], [b for _, b, _ in rows], [a for _, _, a in rows])
    assert content_sha256("quotes", [batch.slice(0, 10), batch.slice(10)]) == expected


# ----- files -----------------------------------------------------------------------------------------------------------------------
def file_request(path: str, **source: Any) -> DatasetImportRequest:
    kind = source.pop("kind", "quotes")
    return DatasetImportRequest.model_validate(
        {"name": "file", "symbol": "XAUUSD", "kind": kind, "source": {"source": source.pop("source", "csv"), "path": path, **source},
         **({"timeframe": "M1"} if kind == "bars" else {})}
    )  # fmt: skip


def table(request: DatasetImportRequest, root: Path) -> pa.Table:
    return pa.Table.from_batches(list(fetch(request, imports_root=root)))


def test_a_generic_csv_is_read_in_its_zone_and_converted_to_utc(tmp_path: Path) -> None:
    (tmp_path / "ticks.csv").write_text(
        "when,b,a\n2026-11-17 05:00:00,2300.1,2300.3\n2026-11-17 05:00:01.5,2300.2,2300.4\n"
    )
    got = table(
        file_request("ticks.csv", timezone="America/New_York", columns={"time": "when", "bid": "b", "ask": "a"}),
        tmp_path,
    )
    assert got.column("ts").to_pylist() == [to_ns(utc(17, 10)), to_ns(utc(17, 10, 0, 1)) + 500_000_000]
    assert got.column("bid").to_pylist() == [2300.1, 2300.2]
    (tmp_path / "epoch.csv").write_text("time,bid,ask\n1763373600000,1.0,1.1\n")
    assert table(file_request("epoch.csv", time_format="epoch_ms"), tmp_path).column("ts").to_pylist() == [
        1763373600000 * 10**6
    ]


def test_a_metatrader_tick_export_carries_unchanged_prices_forward(tmp_path: Path) -> None:
    text = (
        "<DATE>\t<TIME>\t<BID>\t<ASK>\t<LAST>\t<VOLUME>\t<FLAGS>\n"
        "2026.11.17\t10:00:00.000\t\t2300.30\t\t\t4\n"  # an ask alone: no full quote yet, dropped
        "2026.11.17\t10:00:00.100\t2300.10\t\t\t\t2\n"
        "2026.11.17\t10:00:01\t\t2300.40\t\t\t4\n"
    )
    (tmp_path / "XAUUSD_ticks.csv").write_text(text, encoding="utf-8")
    got = table(file_request("XAUUSD_ticks.csv", time_format="mt5"), tmp_path)
    assert got.column("bid").to_pylist() == [2300.10, 2300.10]
    assert got.column("ask").to_pylist() == [2300.30, 2300.40]
    assert got.column("ts").to_pylist()[1] == to_ns(utc(17, 10, 0, 1))


def test_a_parquet_file_with_a_timestamp_column(tmp_path: Path) -> None:
    import pandas as pd

    frame = pd.DataFrame(
        {"time": pd.to_datetime(["2026-11-17T10:00:00Z", "2026-11-17T10:01:00Z"]), "open": [1.0, 1.1], "high": [1.2, 1.2],
         "low": [0.9, 1.0], "close": [1.1, 1.15], "volume": [10.0, None]}
    )  # fmt: skip
    pq.write_table(pa.Table.from_pandas(frame), tmp_path / "bars.parquet")
    got = table(file_request("bars.parquet", source="parquet", kind="bars"), tmp_path)
    assert got.column("ts").to_pylist() == [to_ns(utc(17, 10)), to_ns(utc(17, 10, 1))]
    assert got.column("volume").to_pylist() == [10.0, None]


def test_only_the_import_folders_own_files_are_read(tmp_path: Path) -> None:
    root = tmp_path / "imports"
    root.mkdir()
    (tmp_path / "secret.csv").write_text("time,bid,ask\n")
    with pytest.raises(ValueError):
        file_request("../secret.csv")  # refused by the request itself
    with pytest.raises(ImportFileRefused):
        resolve_import_path(root, "a/../../secret.csv")
    with pytest.raises(NotFound):
        resolve_import_path(root, "missing.csv")
    if os.name == "nt":  # a junction needs no privilege: a folder of the import folder that leads outside it
        import _winapi

        (tmp_path / "outside").mkdir()
        (tmp_path / "outside" / "data.csv").write_text("time,bid,ask\n")
        _winapi.CreateJunction(str(tmp_path / "outside"), str(root / "jdir"))
        with pytest.raises(ImportFileRefused):
            resolve_import_path(root, "jdir/data.csv")
    try:
        os.symlink(tmp_path / "secret.csv", root / "link.csv")
    except OSError:
        pytest.skip("creating a symbolic link needs a privilege on this machine")
    with pytest.raises(ImportFileRefused):
        resolve_import_path(root, "link.csv")


def test_an_unreadable_file_says_why(tmp_path: Path) -> None:
    (tmp_path / "bad.csv").write_text("time,bid,ask\nnot a time,1,2\n")
    with pytest.raises(ImportFileUnreadable, match="could not be read"):
        table(file_request("bad.csv"), tmp_path)
    (tmp_path / "cols.csv").write_text("t,bid,ask\n2026-11-17T10:00:00Z,1,2\n")
    with pytest.raises(ImportFileUnreadable, match="no column 'time'"):
        table(file_request("cols.csv"), tmp_path)


# ----- the catalog -----------------------------------------------------------------------------------------------------------------
def test_the_catalog_writes_one_file_per_day_reads_a_window_and_verifies(tmp_path: Path) -> None:
    catalog = Catalog(tmp_path / "catalog", quota_bytes=10**9)
    batches = list(fetch(synthetic(days=3), imports_root=tmp_path))
    staged = catalog.stage("quotes")
    for b in batches:
        staged.add(b)
    digest = content_sha256("quotes", batches)
    path = catalog.commit(staged, "ds_TEST01", content_sha256=digest)
    assert path == "ds_TEST01"
    assert sorted(catalog.manifest("ds_TEST01")["files"]) == [
        "2026-11-16.parquet",
        "2026-11-17.parquet",
        "2026-11-18.parquet",
    ]
    assert catalog.verify("ds_TEST01")
    whole = catalog.read("ds_TEST01")
    assert content_sha256("quotes", [whole]) == digest
    window = catalog.read("ds_TEST01", to_ns(utc(17, 9)), to_ns(utc(17, 10)))
    assert window.num_rows > 0 and min(window.column("ts").to_pylist()) >= to_ns(utc(17, 9))
    assert not (tmp_path / "catalog" / ".staging").exists() or not any((tmp_path / "catalog" / ".staging").iterdir())


def test_the_quota_refuses_and_leaves_nothing_behind(tmp_path: Path) -> None:
    catalog = Catalog(tmp_path / "catalog", quota_bytes=10_000)
    staged = catalog.stage("quotes")
    for b in fetch(synthetic(), imports_root=tmp_path):
        staged.add(b)
    with pytest.raises(DiskQuotaExceeded):
        catalog.commit(staged, "ds_BIG", content_sha256="0" * 64)
    assert catalog.size_bytes() == 0
