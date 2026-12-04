"""The research catalog (16 §7): ``var/catalog/<dataset_id>/<YYYY-MM-DD>.parquet``, one file per UTC day, plus ``manifest.json``.

* A dataset is written into a staging folder first, then renamed into place: a crash never leaves half a dataset under its name.
* Files are read-only once in place; ``manifest.json`` holds each file's SHA-256 and the content fingerprint; ``verify`` recomputes them.
* A quota bounds the whole catalog: an import that would go over it is refused (``disk_quota_exceeded``), and its staging folder removed.
* Plain Parquet (zstd), engine-free: the engine reads it in lot E2 (ADR 0050 keeps Nautilus out of this package).
"""

from __future__ import annotations

import json
import shutil
import stat
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from trading_os.platform.data.frames import schema_of
from trading_os.platform.data.models import DataKind
from trading_os.platform.data.sessions import NS
from trading_os.shared.errors import NotFound, ValidationFailed
from trading_os.shared.hashing import sha256_bytes

DAY_NS = 86_400 * NS
MANIFEST = "manifest.json"
_ID_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")


class DiskQuotaExceeded(ValidationFailed):
    code = "disk_quota_exceeded"


def _day(ns: int) -> str:
    return datetime.fromtimestamp(ns // DAY_NS * 86_400, UTC).strftime("%Y-%m-%d")


def _checked_id(dataset_id: str) -> str:
    if not dataset_id or not set(dataset_id) <= _ID_CHARS:
        raise ValidationFailed(f"not a dataset id: {dataset_id!r}", code="dataset_id_invalid")
    return dataset_id


@dataclass
class StagedWrite:
    kind: DataKind
    folder: Path
    files: list[str] = field(default_factory=list)
    disordered: bool = False
    _day: str | None = None
    _pending: list[pa.RecordBatch] = field(default_factory=list)

    def add(self, batch: pa.RecordBatch) -> None:
        if batch.num_rows == 0 or self.disordered:
            return
        days = (batch.column("ts").to_numpy(zero_copy_only=False) // DAY_NS).astype(np.int64)
        boundaries = np.flatnonzero(np.diff(days)) + 1
        for start, end in zip(
            np.concatenate(([0], boundaries)), np.concatenate((boundaries, [days.size])), strict=True
        ):
            day = _day(int(days[start]) * DAY_NS)
            if self._day is not None and day != self._day:
                if day < self._day or day in self.files_days():
                    self.disordered = (
                        True  # time went backwards across days: the quality check fails it, nothing more is written
                    )
                    return
                self._flush()
            self._day = day
            self._pending.append(batch.slice(int(start), int(end - start)))

    def files_days(self) -> set[str]:
        return {name.removesuffix(".parquet") for name in self.files}

    def _flush(self) -> None:
        if not self._pending or self._day is None:
            return
        name = f"{self._day}.parquet"
        pq.write_table(
            pa.Table.from_batches(self._pending, schema=schema_of(self.kind)), self.folder / name, compression="zstd"
        )
        self.files.append(name)
        self._pending = []

    def close(self) -> None:
        if not self.disordered:
            self._flush()

    def size_bytes(self) -> int:
        return sum(p.stat().st_size for p in self.folder.iterdir() if p.is_file())


class Catalog:
    def __init__(self, root: Path, *, quota_bytes: int) -> None:
        self.root = root
        self.quota_bytes = quota_bytes

    def size_bytes(self) -> int:
        if not self.root.is_dir():
            return 0
        return sum(p.stat().st_size for p in self.root.rglob("*") if p.is_file())

    def ensure_room(self) -> None:
        used = self.size_bytes()
        if used >= self.quota_bytes:
            raise DiskQuotaExceeded(
                f"the catalog uses {used / 2**30:.2f} GiB of its {self.quota_bytes / 2**30:.2f} GiB: archive or raise the quota",
                details={"usedBytes": used, "quotaBytes": self.quota_bytes},
            )

    def stage(self, kind: DataKind) -> StagedWrite:
        self.ensure_room()
        folder = self.root / ".staging" / uuid.uuid4().hex
        folder.mkdir(parents=True)
        return StagedWrite(kind, folder)

    def discard(self, staged: StagedWrite) -> None:
        shutil.rmtree(staged.folder, ignore_errors=True)

    def commit(self, staged: StagedWrite, dataset_id: str, *, content_sha256: str) -> str:
        """Into place under ``dataset_id``; returns the path the database cites (relative to the catalog's root)."""
        staged.close()
        used = self.size_bytes()
        if used > self.quota_bytes:
            self.discard(staged)
            raise DiskQuotaExceeded(
                f"this dataset would take the catalog to {used / 2**30:.2f} GiB, over its {self.quota_bytes / 2**30:.2f} GiB quota",
                details={"usedBytes": used, "quotaBytes": self.quota_bytes},
            )
        manifest = {
            "kind": staged.kind,
            "contentSha256": content_sha256,
            "files": {name: sha256_bytes((staged.folder / name).read_bytes()) for name in sorted(staged.files)},
        }
        (staged.folder / MANIFEST).write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
        final = self.root / _checked_id(dataset_id)
        staged.folder.rename(final)
        for path in final.iterdir():
            path.chmod(stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
        return final.name

    def manifest(self, dataset_id: str) -> dict[str, Any]:
        path = self.root / _checked_id(dataset_id) / MANIFEST
        if not path.is_file():
            raise NotFound(f"dataset {dataset_id} is not in the catalog", code="dataset_files_missing")
        loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return loaded

    def verify(self, dataset_id: str) -> bool:
        manifest = self.manifest(dataset_id)
        folder = self.root / dataset_id
        return all(
            (folder / name).is_file() and sha256_bytes((folder / name).read_bytes()) == digest
            for name, digest in manifest["files"].items()
        )

    def read(self, dataset_id: str, start_ns: int | None = None, end_ns: int | None = None) -> pa.Table:
        """The rows in ``[start, end)``, in order — only the day files that meet the window are opened."""
        manifest = self.manifest(dataset_id)
        kind: DataKind = manifest["kind"]
        first_day = _day(start_ns) if start_ns is not None else None
        last_day = _day(end_ns - 1) if end_ns is not None else None
        tables = [
            pq.read_table(self.root / dataset_id / name, schema=schema_of(kind))
            for name in sorted(manifest["files"])
            if (first_day is None or name[:10] >= first_day) and (last_day is None or name[:10] <= last_day)
        ]
        table = pa.concat_tables(tables) if tables else schema_of(kind).empty_table()
        if start_ns is not None:
            table = table.filter(pc.greater_equal(table["ts"], start_ns))
        if end_ns is not None:
            table = table.filter(pc.less(table["ts"], end_ns))
        return table
