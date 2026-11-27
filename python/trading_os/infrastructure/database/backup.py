"""The backup a migration needs before it touches a database (ADR 0051 §7, docs/strategy-platform/16 §4.5).

``db migrate`` applies nothing pending without a dump taken just before — the launcher takes it with ``pg_dump -Fc`` inside the database
container and hands its path — or an explicit, written reason not to (a throwaway database). What this module checks is the archive's
integrity *as a file*: it exists, is not empty, carries the custom-format signature and is recent. A trial restore, the stronger proof,
is the monthly check of lot J1; this module does not pretend to be it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from trading_os.shared.errors import TradingOsError

# pg_dump's custom format (-Fc) starts with these five bytes.
CUSTOM_FORMAT_SIGNATURE = b"PGDMP"
DEFAULT_MAX_AGE = timedelta(hours=6)
MIN_NO_BACKUP_REASON = 10


class BackupRefused(TradingOsError):
    """The backup handed to a migration is missing, empty, not a pg_dump archive, or too old: nothing is applied."""

    code = "backup_refused"
    http_status = 409


@dataclass(frozen=True)
class BackupCheck:
    path: Path
    size_bytes: int
    modified_at: datetime


def verify_dump(path: Path, *, now: datetime | None = None, max_age: timedelta = DEFAULT_MAX_AGE) -> BackupCheck:
    """Refuse a backup that could not restore anything. Returns what was checked, for the log."""
    now = now or datetime.now(UTC)
    if not path.is_file():
        raise BackupRefused(f"no backup file at {path}")
    size = path.stat().st_size
    if size <= len(CUSTOM_FORMAT_SIGNATURE):
        raise BackupRefused(f"the backup {path.name} is empty")
    with path.open("rb") as handle:
        signature = handle.read(len(CUSTOM_FORMAT_SIGNATURE))
    if signature != CUSTOM_FORMAT_SIGNATURE:
        raise BackupRefused(f"{path.name} is not a pg_dump custom-format archive (pg_dump -Fc)")
    modified = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
    if now - modified > max_age:
        hours = max_age.total_seconds() / 3600
        raise BackupRefused(f"the backup {path.name} is older than {hours:g} h: take a new one just before migrating")
    return BackupCheck(path=path, size_bytes=size, modified_at=modified)


def check_no_backup_reason(reason: str) -> str:
    """Migrating without a backup is a written decision, never a default (a throwaway database, a first install)."""
    text = reason.strip()
    if len(text) < MIN_NO_BACKUP_REASON:
        raise BackupRefused(
            f"--no-backup needs a reason of at least {MIN_NO_BACKUP_REASON} characters (why nothing can be lost here)"
        )
    return text
