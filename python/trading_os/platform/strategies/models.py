"""What the registry reads and returns (15 §6.2). The shapes the API serves, in camelCase like the rest of the API."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

ActorKind = Literal["human", "agent", "system"]
OriginKind = Literal["builtin", "zip", "file", "git", "agent"]
LicenseStatus = Literal["permissive", "copyleft", "declared_by_user", "unknown", "incompatible"]


class StrategyVersionStatus(StrEnum):
    DRAFT = "DRAFT"
    INSPECTED = "INSPECTED"
    BACKTESTED = "BACKTESTED"
    VALIDATED = "VALIDATED"
    APPROVED = "APPROVED"
    DEPLOYED = "DEPLOYED"
    RETIRED = "RETIRED"


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True)


class StatusEntry(_Model):
    status: StrategyVersionStatus
    actor_kind: ActorKind
    actor: str
    note: str = ""
    recorded_at: datetime


class StrategyVersionSummary(_Model):
    version_id: str
    strategy_id: str
    version_no: int
    parent_version_id: str | None
    author_kind: ActorKind
    author: str
    code_sha256: str
    dependencies_sha256: str
    artifact_path: str
    created_at: datetime
    status: StrategyVersionStatus = Field(description="the current status: the latest row of the version's history")


class StrategyVersionView(StrategyVersionSummary):
    manifest: dict[str, Any]
    param_schema: dict[str, Any]
    history: list[StatusEntry] = Field(description="oldest first")


class Strategy(_Model):
    strategy_id: str
    name: str
    description: str
    author: str
    origin_kind: OriginKind
    origin_ref: str | None
    framework: str
    license_spdx: str | None
    license_status: LicenseStatus
    created_at: datetime


class StrategySummary(Strategy):
    latest_version: StrategyVersionSummary | None


class StrategyDetail(Strategy):
    versions: list[StrategyVersionSummary] = Field(description="newest first")


class StrategyConfig(_Model):
    config_id: str
    version_id: str
    params: dict[str, Any]
    config_sha256: str
    label: str
    author_kind: ActorKind
    author: str
    created_at: datetime


class Registered(_Model):
    """What ``register-builtin`` (or an import) did: ``created`` is false when the same code was already a version."""

    strategy_id: str
    version: StrategyVersionSummary
    created: bool
