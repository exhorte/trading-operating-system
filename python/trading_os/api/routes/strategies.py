"""Strategies, versions, configurations (lot D1; docs/strategy-platform/15 §6.2).

Reading is ``read:platform``; creating a version or a configuration is ``strategy:version:create`` (an agent may, as ``DRAFT``). A
status is asked for on one route whose own capability is ``strategy:version:create``; the registry then checks the status itself:
``APPROVED`` needs ``strategy:approve`` **and** a strengthened gesture (``X-TradingOS-Gesture``, for this very body), ``RETIRED`` needs
``strategy:retire`` — neither is ever an agent's (ADR 0052) — and the statuses that claim evidence are recorded by the services that
produce it, not asked for. The import, the inspection, the source, the diff and the licence declaration of 15 §6.2 come with D2 and D3.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from trading_os.api.routes.governance import Governance, caller, require_gesture
from trading_os.platform.strategies.models import (
    Registered,
    StrategyConfig,
    StrategyDetail,
    StrategySummary,
    StrategyVersionStatus,
    StrategyVersionSummary,
    StrategyVersionView,
)
from trading_os.platform.strategies.registry import StrategyRegistry

router = APIRouter(prefix="/api", tags=["strategies"])


class _Request(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid", frozen=True)


class VersionCreateRequest(_Request):
    artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$", description="a strategy artifact already in the store")
    parent_version_id: str | None = None
    changes: str = Field(default="", max_length=500, description="what changed, recorded with the DRAFT status")


class ConfigCreateRequest(_Request):
    params: dict[str, Any]
    label: str = Field(default="", max_length=120)


class VersionStatusRequest(_Request):
    status: StrategyVersionStatus
    reason: str = Field(default="", max_length=500)


def get_registry(request: Request) -> StrategyRegistry:
    registry: StrategyRegistry = request.app.state.strategies
    return registry


Registry = Annotated[StrategyRegistry, Depends(get_registry)]


# ------------------------------------------------------------------------------------------------------ strategies
@router.get(
    "/strategies", response_model=list[StrategySummary],
    summary="Every strategy with its latest version and that version's current status",
)  # fmt: skip
async def list_strategies(
    registry: Registry,
    origin: Annotated[str | None, Query()] = None,
    framework: Annotated[str | None, Query()] = None,
    status: Annotated[
        StrategyVersionStatus | None, Query(description="the current status of the latest version")
    ] = None,
) -> list[StrategySummary]:
    return await registry.strategies(origin=origin, framework=framework, status=status)


@router.get("/strategies/{strategy_id}", response_model=StrategyDetail, summary="A strategy and its versions")
async def get_strategy(strategy_id: str, registry: Registry) -> StrategyDetail:
    return await registry.strategy(strategy_id)


@router.get(
    "/strategies/{strategy_id}/versions", response_model=list[StrategyVersionSummary],
    summary="The versions of a strategy, newest first, each with its current status",
)  # fmt: skip
async def list_versions(strategy_id: str, registry: Registry) -> list[StrategyVersionSummary]:
    return await registry.versions(strategy_id)


@router.post(
    "/strategies/{strategy_id}/versions", response_model=Registered, status_code=201,
    summary="A DRAFT version from an artifact in the store — the same code is the same version (created: false)",
)  # fmt: skip
async def create_version(
    strategy_id: str, body: VersionCreateRequest, request: Request, registry: Registry
) -> Registered:
    return await registry.create_version(
        caller(request), strategy_id, body.artifact_sha256,
        parent_version_id=body.parent_version_id, changes=body.changes,
    )  # fmt: skip


# ------------------------------------------------------------------------------------------------------ versions
@router.get(
    "/strategy-versions/{version_id}", response_model=StrategyVersionView,
    summary="A version: manifest, fingerprints, parameter schema, status history",
)  # fmt: skip
async def get_version(version_id: str, registry: Registry) -> StrategyVersionView:
    return await registry.version(version_id)


@router.get(
    "/strategy-versions/{version_id}/params-schema", response_model=dict[str, Any],
    summary="The JSON schema of the version's parameters (bounds, defaults, descriptions)",
)  # fmt: skip
async def params_schema(version_id: str, registry: Registry) -> dict[str, Any]:
    return (await registry.version(version_id)).param_schema


@router.post(
    "/strategy-versions/{version_id}/configs", response_model=StrategyConfig, status_code=201,
    summary="A configuration, checked against the version's schema and named by its fingerprint (same values, same configuration)",
)  # fmt: skip
async def create_config(
    version_id: str, body: ConfigCreateRequest, request: Request, registry: Registry
) -> StrategyConfig:
    config, _ = await registry.add_config(caller(request), version_id, body.params, body.label)
    return config


@router.get(
    "/strategy-versions/{version_id}/configs", response_model=list[StrategyConfig],
    summary="The configurations of a version, oldest first",
)  # fmt: skip
async def list_configs(version_id: str, registry: Registry) -> list[StrategyConfig]:
    return await registry.configs(version_id)


@router.post(
    "/strategy-versions/{version_id}/status", response_model=StrategyVersionView,
    summary="Ask for APPROVED (strategy:approve and a strengthened gesture) or RETIRED (strategy:retire); returns the history",
)  # fmt: skip
async def request_status(
    version_id: str, body: VersionStatusRequest, request: Request, registry: Registry, governance: Governance
) -> StrategyVersionView:
    return await registry.request_status(
        caller(request), version_id, body.status, body.reason, gesture=lambda: require_gesture(request, governance)
    )
