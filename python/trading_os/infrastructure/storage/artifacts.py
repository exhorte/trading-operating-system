"""The artifact store (docs/strategy-platform/15 §1.1, 16 §7): files and folders kept by their SHA-256, never modified once written.

* An artifact is addressed by its fingerprint: ``strategies/<sha256>/`` for a folder (a strategy's code), ``reports/<sha256>.html`` for a
  file. The database cites ``ArtifactRef.rel_path`` — relative, no drive, no ``..``: the shape migration 0007 accepts.
* Writing the same content twice is writing it once: the second ``put`` finds it, checks it, and returns the same reference.
* A folder is copied, never moved, and refused if it holds a symbolic link or a junction (a link would let an artifact point outside
  itself). ``__pycache__`` and ``.git`` are left out. The copy lands in a temporary folder first and is renamed into place, so a crash
  never leaves half an artifact under its final name. Copied files are made read-only.
* ``verify`` recomputes the fingerprint: an artifact that no longer matches is not one.
"""

from __future__ import annotations

import os
import shutil
import stat
import uuid
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from trading_os.shared.errors import ValidationFailed
from trading_os.shared.hashing import sha256_bytes, tree_hash

EXCLUDED_NAMES = frozenset({"__pycache__", ".git"})


class ArtifactKind(StrEnum):
    STRATEGY = "strategies"
    RUN = "runs"
    REPORT = "reports"


class ArtifactRefused(ValidationFailed):
    code = "artifact_refused"


@dataclass(frozen=True)
class ArtifactRef:
    kind: ArtifactKind
    sha256: str
    rel_path: str  # relative to the store's root, POSIX separators
    tree: bool  # a folder (put_tree) or a single file (put_file)


def _files(source: Path) -> list[Path]:
    found: list[Path] = []
    for current, dirs, names in os.walk(source, followlinks=False):
        here = Path(current)
        for name in list(dirs):
            entry = here / name
            if entry.is_symlink() or entry.is_junction():
                raise ArtifactRefused(
                    f"{entry.relative_to(source).as_posix()} is a link: an artifact holds only its own files"
                )
            if name in EXCLUDED_NAMES:
                dirs.remove(name)
        for name in names:
            entry = here / name
            if entry.is_symlink():
                raise ArtifactRefused(
                    f"{entry.relative_to(source).as_posix()} is a link: an artifact holds only its own files"
                )
            found.append(entry)
    return found


def _read_only(path: Path) -> None:
    path.chmod(stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)


class ArtifactStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _staging(self) -> Path:
        staging = self.root / ".staging" / uuid.uuid4().hex
        staging.mkdir(parents=True)
        return staging

    def put_tree(self, kind: ArtifactKind, source: Path) -> ArtifactRef:
        if not source.is_dir():
            raise ArtifactRefused(f"{source} is not a folder")
        files = _files(source)
        if not files:
            raise ArtifactRefused(f"{source} holds no file")
        digest = tree_hash(files, source)
        ref = ArtifactRef(kind, digest, f"{kind.value}/{digest}", tree=True)
        final = self.path(ref)
        if final.exists():
            if not self.verify(ref):
                raise ArtifactRefused(f"the stored artifact {ref.rel_path} no longer matches its fingerprint")
            return ref
        staging = self._staging()
        try:
            for file in files:
                target = staging / file.relative_to(source)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, target)
            if tree_hash([staging / f.relative_to(source) for f in files], staging) != digest:
                raise ArtifactRefused(f"{source} changed while it was being copied")
            final.parent.mkdir(parents=True, exist_ok=True)
            staging.rename(final)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        for file in _files(final):
            _read_only(file)
        return ref

    def put_file(self, kind: ArtifactKind, source: Path) -> ArtifactRef:
        if not source.is_file() or source.is_symlink():
            raise ArtifactRefused(f"{source} is not a regular file")
        data = source.read_bytes()
        digest = sha256_bytes(data)
        ref = ArtifactRef(kind, digest, f"{kind.value}/{digest}{source.suffix.lower()}", tree=False)
        final = self.path(ref)
        if final.exists():
            if not self.verify(ref):
                raise ArtifactRefused(f"the stored artifact {ref.rel_path} no longer matches its fingerprint")
            return ref
        staging = self._staging()
        try:
            temporary = staging / final.name
            temporary.write_bytes(data)
            final.parent.mkdir(parents=True, exist_ok=True)
            temporary.rename(final)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        _read_only(final)
        return ref

    def path(self, ref: ArtifactRef) -> Path:
        candidate = (self.root / ref.rel_path).resolve()
        if not candidate.is_relative_to(self.root.resolve()):
            raise ArtifactRefused(f"{ref.rel_path} points outside the store")
        return candidate

    def verify(self, ref: ArtifactRef) -> bool:
        target = self.path(ref)
        if ref.tree:
            return target.is_dir() and tree_hash(_files(target), target) == ref.sha256
        return target.is_file() and sha256_bytes(target.read_bytes()) == ref.sha256
