"""The strategy registry (lot D1): register a strategy's code as an immutable version, add configurations, record statuses, read them.

* **Same code, same version** — a version is named by the fingerprint of its code: registering a folder whose tree is already a version
  of that strategy returns that version (``created = False``), however many times it is done. Registrations of one strategy are
  serialised (an advisory lock), so two at once cannot both create it.
* A version is created ``DRAFT``, by its author; its manifest and parameter schema are read from the stored copy.
* A configuration is checked against the version's stored JSON schema (no strategy code runs for that), completed with the schema's
  defaults, and named by ``config_sha256`` — the same values are the same configuration. Rules that tie several parameters together
  (a model validator) are not in a JSON schema: they are checked when a run loads the model.
* Statuses follow ``lifecycle``.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from trading_os.governance.principals import Principal
from trading_os.infrastructure.database.pool import Database
from trading_os.infrastructure.storage.artifacts import ArtifactStore
from trading_os.platform.engine.manifest import config_hash
from trading_os.platform.sdk.manifest import MANIFEST_FILE
from trading_os.platform.strategies.artifacts import StrategySnapshot, read_artifact, snapshot_folder, stored_strategy
from trading_os.platform.strategies.lifecycle import (
    GESTURE_STATUSES,
    StatusNotByRequest,
    actor_kind,
    check_requested,
    check_transition,
)
from trading_os.platform.strategies.models import (
    LicenseStatus,
    OriginKind,
    Registered,
    StrategyConfig,
    StrategyDetail,
    StrategySummary,
    StrategyVersionStatus,
    StrategyVersionSummary,
    StrategyVersionView,
)
from trading_os.platform.strategies.repository import StrategyRepository
from trading_os.shared.errors import Conflict, NotFound, ValidationFailed
from trading_os.shared.ids import new_platform_id

REGISTRAR = Principal("service", "service:strategy-registry", frozenset())
PERMISSIVE = ("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "0BSD", "Unlicense", "Zlib", "PSF-2.0")
COPYLEFT_PREFIXES = ("GPL-", "AGPL-", "LGPL-", "MPL-", "EPL-")
MAX_PARAM_ERRORS = 20


class ParamsInvalid(ValidationFailed):
    code = "params_invalid"


class VersionRetired(Conflict):
    code = "version_retired"


class GestureNeeded(ValidationFailed):
    code = "gesture_required"


def license_status(spdx: str) -> LicenseStatus:
    """What the registry can say from the manifest alone. The import (D2) reads the licence files themselves."""
    if spdx.startswith("LicenseRef-"):
        return "declared_by_user"
    if spdx in PERMISSIVE:
        return "permissive"
    if spdx.startswith(COPYLEFT_PREFIXES):
        return "copyleft"
    return "unknown"


def complete_params(schema: Mapping[str, Any], params: Mapping[str, Any]) -> dict[str, Any]:
    """The values as a run will see them: the schema's defaults for what is not given, a whole number given for a ``number`` field
    written as the float it becomes (so ``6`` and ``6.0`` are the same configuration, as they are for the parameter model)."""
    complete = dict(params)
    for name, spec in (schema.get("properties") or {}).items():
        if name not in complete and isinstance(spec, dict) and "default" in spec:
            complete[name] = spec["default"]
        value = complete.get(name)
        if (
            isinstance(spec, dict)
            and spec.get("type") == "number"
            and isinstance(value, int)
            and not isinstance(value, bool)
        ):
            complete[name] = float(value)
    return complete


def builtin_folders(root: Path, names: tuple[str, ...] = ()) -> list[Path]:
    """The strategies under ``root`` (``python/strategies``): every folder with a manifest, the template (``_…``) only when named."""
    if names:
        folders = [root / name for name in names]
        missing = [f.name for f in folders if not (f / MANIFEST_FILE).is_file()]
        if missing:
            raise NotFound(f"no strategy folder with a {MANIFEST_FILE} named {', '.join(missing)} under {root}")
        return folders
    return sorted(
        p for p in root.iterdir() if p.is_dir() and not p.name.startswith("_") and (p / MANIFEST_FILE).is_file()
    )


class StrategyRegistry:
    def __init__(self, db: Database, store: ArtifactStore) -> None:
        self.repo = StrategyRepository(db)
        self.store = store

    # ------------------------------------------------------------------------------------------ versions
    async def register_folder(
        self, principal: Principal, source: Path, *, origin_kind: OriginKind = "builtin", origin_ref: str | None = None
    ) -> Registered:
        snapshot = await asyncio.to_thread(snapshot_folder, self.store, source)
        return await self._register(principal, snapshot, origin_kind=origin_kind, origin_ref=origin_ref)

    async def register_builtin(
        self, root: Path, names: tuple[str, ...] = (), principal: Principal = REGISTRAR
    ) -> list[Registered]:
        return [
            await self.register_folder(principal, folder, origin_ref=f"python/strategies/{folder.name}")
            for folder in builtin_folders(root, names)
        ]

    async def create_version(
        self,
        principal: Principal,
        strategy_id: str,
        artifact_sha256: str,
        *,
        parent_version_id: str | None = None,
        changes: str = "",
    ) -> Registered:
        """A version of an existing strategy from an artifact already in the store (an import, an agent's variant)."""
        if await self.repo.strategy(strategy_id) is None:
            raise NotFound(f"no strategy {strategy_id!r}", code="strategy_not_found")
        snapshot = await asyncio.to_thread(read_artifact, self.store, stored_strategy(artifact_sha256))
        if snapshot.manifest.strategy.name != strategy_id:
            raise ValidationFailed(
                f"this artifact is strategy {snapshot.manifest.strategy.name!r}, not {strategy_id!r}",
                code="artifact_strategy_mismatch",
            )
        if parent_version_id is not None:
            parent = await self.repo.version(parent_version_id)
            if parent is None or parent.strategy_id != strategy_id:
                raise ValidationFailed(
                    f"{parent_version_id!r} is not a version of {strategy_id!r}", code="parent_version_invalid"
                )
        return await self._register(principal, snapshot, parent_version_id=parent_version_id, note=changes)

    async def _register(
        self,
        principal: Principal,
        snapshot: StrategySnapshot,
        *,
        origin_kind: OriginKind = "builtin",
        origin_ref: str | None = None,
        parent_version_id: str | None = None,
        note: str = "",
    ) -> Registered:
        section = snapshot.manifest.strategy
        strategy_id = section.name
        kind = actor_kind(principal)
        async with self.repo.db.transaction() as conn:
            await self.repo.lock_strategy(conn, strategy_id)
            await self.repo.ensure_strategy(
                conn,
                {
                    "strategy_id": strategy_id, "name": section.display, "description": "", "author": principal.id,
                    "origin_kind": origin_kind, "origin_ref": origin_ref, "framework": section.framework,
                    "license_spdx": section.license, "license_status": license_status(section.license),
                },
            )  # fmt: skip
            version_id = await self.repo.version_with_code(conn, strategy_id, snapshot.code_sha256)
            created = version_id is None
            if version_id is None:
                version_id = new_platform_id("ver")
                await self.repo.insert_version(
                    conn,
                    {
                        "version_id": version_id, "strategy_id": strategy_id,
                        "version_no": await self.repo.next_version_no(conn, strategy_id),
                        "parent_version_id": parent_version_id, "author_kind": kind, "author": principal.id,
                        "code_sha256": snapshot.code_sha256, "dependencies_sha256": snapshot.dependencies_sha256,
                        "param_schema": snapshot.param_schema, "manifest": snapshot.manifest_json,
                        "artifact_path": snapshot.ref.rel_path,
                    },
                )  # fmt: skip
                await self.repo.insert_status(conn, version_id, StrategyVersionStatus.DRAFT, kind, principal.id, note)
        return Registered(strategy_id=strategy_id, version=await self._summary(version_id), created=created)

    async def _summary(self, version_id: str) -> StrategyVersionSummary:
        view = await self.version(version_id)
        return StrategyVersionSummary.model_validate(view.model_dump(include=set(StrategyVersionSummary.model_fields)))

    # ------------------------------------------------------------------------------------------ reads
    async def strategies(
        self, *, origin: str | None = None, framework: str | None = None, status: StrategyVersionStatus | None = None
    ) -> list[StrategySummary]:
        return [
            s
            for s in await self.repo.strategies()
            if (origin is None or s.origin_kind == origin)
            and (framework is None or s.framework == framework)
            and (status is None or (s.latest_version is not None and s.latest_version.status == status))
        ]

    async def strategy(self, strategy_id: str) -> StrategyDetail:
        found = await self.repo.strategy(strategy_id)
        if found is None:
            raise NotFound(f"no strategy {strategy_id!r}", code="strategy_not_found")
        return StrategyDetail(**found.model_dump(), versions=await self.repo.versions(strategy_id))

    async def versions(self, strategy_id: str) -> list[StrategyVersionSummary]:
        return (await self.strategy(strategy_id)).versions

    async def version(self, version_id: str) -> StrategyVersionView:
        found = await self.repo.version(version_id)
        if found is None:
            raise NotFound(f"no strategy version {version_id!r}", code="version_not_found")
        return found

    # ------------------------------------------------------------------------------------------ configurations
    async def add_config(
        self, principal: Principal, version_id: str, params: Mapping[str, Any], label: str = ""
    ) -> tuple[StrategyConfig, bool]:
        version = await self.version(version_id)
        if version.status is StrategyVersionStatus.RETIRED:
            raise VersionRetired(f"{version_id} is RETIRED: a configuration is added to a living version")
        complete = complete_params(version.param_schema, params)
        errors = sorted(Draft202012Validator(version.param_schema).iter_errors(complete), key=lambda e: list(e.path))
        if errors:
            raise ParamsInvalid(
                "the parameters do not satisfy the version's schema",
                details={
                    "errors": [
                        {"loc": [str(p) for p in e.path], "msg": e.message[:200]} for e in errors[:MAX_PARAM_ERRORS]
                    ]
                },
            )
        sha = config_hash(complete)
        existing = await self.repo.config_by_sha(version_id, sha)
        if existing is not None:
            return existing, False
        async with self.repo.db.transaction() as conn:
            await self.repo.insert_config(
                conn,
                {
                    "config_id": new_platform_id("cfg"), "version_id": version_id, "params": complete,
                    "config_sha256": sha, "label": label, "author_kind": actor_kind(principal), "author": principal.id,
                },
            )  # fmt: skip
        stored = await self.repo.config_by_sha(version_id, sha)
        assert stored is not None
        return stored, True

    async def configs(self, version_id: str) -> list[StrategyConfig]:
        await self.version(version_id)
        return await self.repo.configs(version_id)

    # ------------------------------------------------------------------------------------------ statuses
    async def request_status(
        self,
        principal: Principal,
        version_id: str,
        status: StrategyVersionStatus,
        note: str = "",
        *,
        gesture: Callable[[], Awaitable[str]] | None = None,
    ) -> StrategyVersionView:
        """A status asked for through the API (APPROVED, RETIRED). Who may ask is checked first, then the transition, then — for
        APPROVED — the strengthened gesture is consumed, so a refused request never uses up a proof."""
        check_requested(principal, status)
        current = (await self.version(version_id)).status
        check_transition(current, status)
        if status in GESTURE_STATUSES:
            if gesture is None:
                raise GestureNeeded(f"{status.value} needs a strengthened gesture")
            note = f"{note} [gesture {await gesture()}]".strip()
        return await self._append(principal, version_id, status, note)

    async def record_status(
        self, principal: Principal, version_id: str, status: StrategyVersionStatus, note: str = ""
    ) -> StrategyVersionView:
        """A status recorded by the service that produced its evidence (the inspector, the research worker, the deployment
        service). Not reachable through the API, and never an agent's."""
        if principal.kind == "agent":
            raise StatusNotByRequest(f"{status.value} is recorded by a service, not by an agent")
        return await self._append(principal, version_id, status, note)

    async def _append(
        self, principal: Principal, version_id: str, status: StrategyVersionStatus, note: str
    ) -> StrategyVersionView:
        async with self.repo.db.transaction() as conn:
            current = await self.repo.current_status(conn, version_id, lock=True)
            if current is None:
                raise NotFound(f"no strategy version {version_id!r}", code="version_not_found")
            check_transition(current, status)
            await self.repo.insert_status(conn, version_id, status, actor_kind(principal), principal.id, note[:500])
        return await self.version(version_id)
