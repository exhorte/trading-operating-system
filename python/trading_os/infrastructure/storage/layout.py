"""The layout of ``var/`` (ignored by Git; docs/strategy-platform/14 §4). One place names every folder, so no module builds a path to
another's data by hand, and the paths a container may see (``sandbox``, ``catalog``, ``artifacts``) are the ones Docker Desktop's file
sharing is restricted to (19 §6.4)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class VarLayout:
    root: Path  # the repository's var/ folder

    @classmethod
    def for_repo(cls, repo_root: Path) -> VarLayout:
        return cls(repo_root / "var")

    @property
    def catalog(self) -> Path:
        return self.root / "catalog"

    @property
    def artifacts(self) -> Path:
        return self.root / "artifacts"

    @property
    def sandbox(self) -> Path:
        return self.root / "sandbox"

    @property
    def logs(self) -> Path:
        return self.root / "logs"
