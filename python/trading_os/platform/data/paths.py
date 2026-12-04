"""The import folder (``var/imports``): the only place a file import reads from. A path is relative, resolved, checked to stay inside,
and a link on the way is refused — an agent's import cannot read the core's files. Arrow-free, so the API can check a path at once."""

from __future__ import annotations

from pathlib import Path

from trading_os.shared.errors import NotFound, ValidationFailed

IMPORT_SUFFIXES = (".csv", ".txt", ".parquet")


class ImportFileRefused(ValidationFailed):
    code = "import_file_refused"


def resolve_import_path(imports_root: Path, relative: str) -> Path:
    root = imports_root.resolve()
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root):
        raise ImportFileRefused(f"{relative} points outside the import folder")
    current = imports_root
    for part in Path(relative).parts:
        current = current / part
        if current.is_symlink() or current.is_junction():
            raise ImportFileRefused(f"{relative} goes through a link: only the import folder's own files are read")
    if not candidate.is_file():
        raise NotFound(f"no file {relative} in the import folder", code="import_file_not_found")
    return candidate


def import_files(imports_root: Path, limit: int = 200) -> list[str]:
    if not imports_root.is_dir():
        return []
    found = [
        p.relative_to(imports_root).as_posix()
        for p in sorted(imports_root.rglob("*"))
        if p.is_file() and not p.is_symlink() and p.suffix.lower() in IMPORT_SUFFIXES
    ]
    return found[:limit]
