"""A strategy folder becomes an immutable artifact, and what the registry needs is read from that copy (16 §7, 15 §2.2, §2.3).

* The folder is copied into the artifact store (``strategies/<sha256>/``): the fingerprint of the tree is the version's
  ``code_sha256`` — the same code is the same fingerprint, whatever its folder or its date.
* The manifest (``strategy.toml``) is read from the copy without running anything.
* The parameter schema needs the parameter model, i.e. the strategy's own code. It is imported **in a child process** (isolated mode,
  no bytecode written into the artifact, a time limit), never in the core: a strategy's import-time code cannot touch the core's
  memory, and a module of the same name from another strategy cannot be mixed in.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from trading_os.infrastructure.storage.artifacts import ArtifactKind, ArtifactRef, ArtifactRefused, ArtifactStore
from trading_os.platform.sdk.manifest import ManifestError, StrategyManifest, load_manifest
from trading_os.shared.errors import ValidationFailed
from trading_os.shared.hashing import sha256_json

SCHEMA_TIMEOUT_SECONDS = 60.0

# Run in the child: import the model from the artifact folder, check it is a parameter model, print its JSON schema.
_EXTRACT = """
import json, sys
from pathlib import Path
from trading_os.platform.sdk.manifest import load_entrypoint
from trading_os.platform.sdk.params import StrategyParams, params_json_schema
model = load_entrypoint(Path(sys.argv[1]), sys.argv[2])
if not (isinstance(model, type) and issubclass(model, StrategyParams)):
    raise SystemExit(f"{sys.argv[2]} is not a StrategyParams model")
sys.stdout.write(json.dumps(params_json_schema(model)))
"""


class StrategyArtifactInvalid(ValidationFailed):
    code = "strategy_artifact_invalid"


@dataclass(frozen=True)
class StrategySnapshot:
    ref: ArtifactRef
    manifest: StrategyManifest
    param_schema: dict[str, Any]

    @property
    def code_sha256(self) -> str:
        return self.ref.sha256

    @property
    def manifest_json(self) -> dict[str, Any]:
        return self.manifest.model_dump(mode="json", by_alias=True)

    @property
    def dependencies_sha256(self) -> str:
        """The locked dependency list, as declared (each one pinned and hashed, 15 §2.2): an empty list has a fingerprint too."""
        return sha256_json(sorted(self.manifest.dependencies.python))


def extract_param_schema(root: Path, params_ref: str, *, timeout: float = SCHEMA_TIMEOUT_SECONDS) -> dict[str, Any]:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    try:
        done = subprocess.run(
            [sys.executable, "-I", "-B", "-c", _EXTRACT, str(root), params_ref],
            capture_output=True, text=True, encoding="utf-8", timeout=timeout, env=env, check=False,
        )  # fmt: skip
    except subprocess.TimeoutExpired as exc:
        raise StrategyArtifactInvalid(f"reading the parameter model took more than {timeout:.0f} s") from exc
    if done.returncode != 0:
        last = (done.stderr.strip().splitlines() or ["no message"])[-1][:300]
        raise StrategyArtifactInvalid(f"the parameter model {params_ref!r} could not be read: {last}")
    try:
        schema = json.loads(done.stdout)
    except json.JSONDecodeError as exc:
        raise StrategyArtifactInvalid("the parameter model printed something that is not a JSON schema") from exc
    if not isinstance(schema, dict):
        raise StrategyArtifactInvalid("the parameter schema is not a JSON object")
    return schema


def read_artifact(store: ArtifactStore, ref: ArtifactRef) -> StrategySnapshot:
    """The manifest and the parameter schema of a stored strategy artifact, both read from the copy."""
    root = store.path(ref)
    if not store.verify(ref):
        raise StrategyArtifactInvalid(f"the artifact {ref.rel_path} is missing or no longer matches its fingerprint")
    try:
        manifest = load_manifest(root)
    except ManifestError as exc:
        raise StrategyArtifactInvalid(str(exc)) from exc
    return StrategySnapshot(ref, manifest, extract_param_schema(root, manifest.strategy.params))


def snapshot_folder(store: ArtifactStore, source: Path) -> StrategySnapshot:
    """Copy ``source`` into the store (or find the identical copy already there), then read it."""
    try:
        load_manifest(source)  # refuse a folder that is not a strategy before copying anything
        ref = store.put_tree(ArtifactKind.STRATEGY, source)
    except ManifestError as exc:
        raise StrategyArtifactInvalid(str(exc)) from exc
    except ArtifactRefused as exc:
        raise StrategyArtifactInvalid(exc.safe_message) from exc
    return read_artifact(store, ref)


def stored_strategy(sha256: str) -> ArtifactRef:
    if len(sha256) != 64 or any(ch not in "0123456789abcdef" for ch in sha256):
        raise StrategyArtifactInvalid("an artifact is named by its SHA-256: 64 lowercase hexadecimal characters")
    return ArtifactRef(ArtifactKind.STRATEGY, sha256, f"{ArtifactKind.STRATEGY.value}/{sha256}", tree=True)
