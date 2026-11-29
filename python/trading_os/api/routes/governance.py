"""Governance (ADR 0052, lot C6): who is calling, the strengthened gesture (the passphrase alone), the agents' tokens.

The gesture is made in two steps (docs/strategy-platform/15 §6.1): ``POST /api/governance/gestures`` with the passphrase and the act —
``op`` (``"METHOD /path/template"``), ``target`` (the real path) and ``payloadSha256`` (SHA-256 of the exact bytes of the body that will
be sent) — returns a proof; the operation is then called with ``X-TradingOS-Gesture: <proof>``. The passphrase never travels with the
business request, and nothing here ever returns it.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from trading_os.api.capabilities import principal_of
from trading_os.api.schemas.governance import GestureRequest, PassphraseChangeRequest
from trading_os.app.dependencies import Core
from trading_os.governance.principals import OWNER, Principal
from trading_os.governance.service import GovernanceService

router = APIRouter(prefix="/api/governance", tags=["governance"])

GESTURE_HEADER = "x-tradingos-gesture"


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid", frozen=True)


def get_governance(request: Request) -> GovernanceService:
    service: GovernanceService = request.app.state.governance
    return service


Governance = Annotated[GovernanceService, Depends(get_governance)]


def caller(request: Request) -> Principal:
    return (
        principal_of(request) or OWNER
    )  # the capability check has already run: a call without a principal does not get here


async def require_gesture(request: Request, governance: Governance) -> str:
    """For the routes that engage money or rights (ADR 0052 §5): the proof in the header, for this very act and this very body."""
    route = request.scope.get("route")
    template = getattr(route, "path", request.url.path)
    body = await request.body()
    return await governance.consume_gesture(
        request.headers.get(GESTURE_HEADER),
        caller(request),
        op=f"{request.method} {template}",
        target=request.url.path,
        payload_sha256=hashlib.sha256(body).hexdigest(),
    )


Gesture = Annotated[str, Depends(require_gesture)]


# ------------------------------------------------------------------------------------------------------ who am I
class WhoAmI(_Model):
    principal_id: str
    kind: str
    capabilities: list[str]
    database_role: str = Field(description="current_user of this request's statements: tradingos_agent for an agent")


@router.get(
    "/whoami", response_model=WhoAmI, summary="The principal of this call, its capabilities and its database role"
)
async def whoami(request: Request, c: Core) -> WhoAmI:
    principal = caller(request)
    role = await c.db.fetch_value("SELECT current_user")
    return WhoAmI(
        principal_id=principal.id,
        kind=principal.kind,
        capabilities=sorted(cap.value for cap in principal.capabilities),
        database_role=str(role),
    )


# ------------------------------------------------------------------------------------------------------ gestures
class GestureProofOut(_Model):
    gesture_id: str
    expires_at: datetime


@router.post(
    "/gestures", response_model=GestureProofOut, status_code=201, summary="Make a strengthened gesture for one act"
)
async def make_gesture(body: GestureRequest, request: Request, governance: Governance) -> GestureProofOut:
    proof = await governance.create_gesture(
        caller(request),
        op=body.op,
        target=body.target,
        payload_sha256=body.payload_sha256,
        passphrase=body.passphrase.get_secret_value(),
    )
    return GestureProofOut(gesture_id=proof.gesture_id, expires_at=proof.expires_at)


class GestureOut(_Model):
    gesture_id: str
    principal_id: str
    op: str
    target: str
    outcome: str
    reason: str | None
    issued_at: datetime
    expires_at: datetime
    used_at: datetime | None


@router.get(
    "/gestures",
    response_model=list[GestureOut],
    summary="The latest gestures, verified or refused (never a passphrase)",
)
async def gestures(governance: Governance) -> list[GestureOut]:
    return [GestureOut.model_validate(g, from_attributes=True) for g in await governance.recent_gestures()]


# ------------------------------------------------------------------------------------------------------ passphrase
class PassphraseStatus(_Model):
    set: bool
    updated_at: datetime | None


@router.get(
    "/passphrase", response_model=PassphraseStatus, summary="Whether the owner's passphrase is set (never its value)"
)
async def passphrase_status(governance: Governance) -> PassphraseStatus:
    is_set, updated = await governance.passphrase_status()
    return PassphraseStatus(set=is_set, updated_at=updated)


@router.post(
    "/passphrase", response_model=PassphraseStatus, summary="Change the passphrase (the current one is required)"
)
async def change_passphrase(body: PassphraseChangeRequest, governance: Governance) -> PassphraseStatus:
    await governance.change_passphrase(
        body.current_passphrase.get_secret_value(), body.new_passphrase.get_secret_value()
    )
    is_set, updated = await governance.passphrase_status()
    return PassphraseStatus(set=is_set, updated_at=updated)


# ------------------------------------------------------------------------------------------------------ capability grants
# A token is issued in a terminal (``python -m trading_os governance issue-token``, after the passphrase), never through the API: a
# secret comes in, it never goes out (tests/architecture/test_invariants.py). The API lists the grants and revokes them.
class GrantOut(_Model):
    id: str
    principal_id: str
    capabilities: list[str]
    issued_at: datetime
    expires_at: datetime
    issued_by: str
    revoked_at: datetime | None
    revoked_by: str | None


@router.get(
    "/tokens", response_model=list[GrantOut], summary="The capability grants of agents and services (never a value)"
)
async def tokens(governance: Governance) -> list[GrantOut]:
    return [
        GrantOut(
            id=t.token_id,
            principal_id=t.principal_id,
            capabilities=list(t.capabilities),
            issued_at=t.issued_at,
            expires_at=t.expires_at,
            issued_by=t.issued_by,
            revoked_at=t.revoked_at,
            revoked_by=t.revoked_by,
        )
        for t in await governance.list_tokens()
    ]


class RevokeRequest(_Model):
    reason: str = Field(default="", max_length=500)


class RevokeResult(_Model):
    revoked: bool


@router.post(
    "/tokens/{grant_id}/revoke", response_model=RevokeResult, summary="Revoke a grant now (no gesture: it is a brake)"
)
async def revoke_token(grant_id: str, body: RevokeRequest, request: Request, governance: Governance) -> RevokeResult:
    return RevokeResult(revoked=await governance.revoke_token(grant_id, by=caller(request), reason=body.reason))
