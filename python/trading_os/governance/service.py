"""The ``governance`` schema, through the owner's connection only (migration 0009; docs/strategy-platform/19 §2 to §4).

**Gestures** (the passphrase alone, Exhorte's decision of 2026-11-28):

1. ``create_gesture`` — the cockpit sends the passphrase **with** the act it is for (``op`` = ``"METHOD /path/template"``, ``target`` =
   the real path, ``payload_sha256`` = SHA-256 of the exact bytes of the request body); a proof ``ges_…`` comes back, valid 120 s;
2. ``consume_gesture`` — the operation itself is called with that proof, which must name the same act, by the same human, unexpired, and
   is used once (the primary key of ``gesture_use``). The passphrase never travels with the business request.

Five refusals in fifteen minutes lock the gesture (``gesture_locked``); every refusal is a row. Times are the database's.

**Tokens** — issued for agents and services only, with capabilities checked against the deny list (and again by the database), shown
once, looked up by their digest, revoked once.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import psycopg

from trading_os.governance.capabilities import Capability, assert_grantable
from trading_os.governance.passphrase import check_new_passphrase, hash_passphrase, verify_passphrase
from trading_os.governance.principals import OWNER, CapabilityMissing, Principal, PrincipalKind
from trading_os.governance.tokens import looks_like_a_token, new_token, token_digest
from trading_os.infrastructure.database.pool import Database, acting_as
from trading_os.shared.errors import Conflict, Forbidden, TradingOsError, ValidationFailed
from trading_os.shared.ids import new_platform_id

logger = logging.getLogger(__name__)

GESTURE_LIFETIME = timedelta(seconds=120)
LOCK_WINDOW = timedelta(minutes=15)
LOCK_AFTER_REFUSALS = 5
MAX_TOKEN_LIFETIME = timedelta(days=90)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_PRINCIPAL_NAME = re.compile(r"^[a-z0-9][a-z0-9_.-]{1,40}$")


class GestureRequired(Forbidden):
    code = "gesture_required"


class GestureInvalid(Forbidden):
    code = "gesture_invalid"


class GestureExpired(Forbidden):
    code = "gesture_expired"


class GestureLocked(TradingOsError):
    code = "gesture_locked"
    http_status = 429


class PassphraseNotSet(Conflict):
    code = "passphrase_not_set"


class PassphraseAlreadySet(Conflict):
    code = "passphrase_already_set"


@dataclass(frozen=True)
class GestureProof:
    gesture_id: str
    expires_at: datetime


@dataclass(frozen=True)
class IssuedToken:
    token_id: str
    token: str  # shown once; never stored
    principal_id: str
    capabilities: tuple[str, ...]
    expires_at: datetime


@dataclass(frozen=True)
class TokenView:
    token_id: str
    principal_id: str
    capabilities: tuple[str, ...]
    issued_at: datetime
    expires_at: datetime
    issued_by: str
    revoked_at: datetime | None
    revoked_by: str | None


@dataclass(frozen=True)
class GestureView:
    gesture_id: str
    principal_id: str
    op: str
    target: str
    outcome: str
    reason: str | None
    issued_at: datetime
    expires_at: datetime
    used_at: datetime | None


class GovernanceService:
    def __init__(self, db: Database) -> None:
        self._db = db

    # ------------------------------------------------------------------------------------------ principals
    async def ensure_principal(self, principal_id: str, kind: PrincipalKind, display_name: str = "") -> None:
        with acting_as(None):
            await self._db.execute(
                "INSERT INTO governance.principal (principal_id, kind, display_name) VALUES (%s, %s, %s)"
                " ON CONFLICT (principal_id) DO NOTHING",
                (principal_id, kind, display_name),
            )

    # ------------------------------------------------------------------------------------------ passphrase
    async def passphrase_status(self) -> tuple[bool, datetime | None]:
        with acting_as(None):
            row = await self._db.fetch_one(
                "SELECT updated_at FROM governance.owner_secret WHERE principal_id = %s", (OWNER.id,)
            )
        return (row is not None, row["updated_at"] if row else None)

    async def set_first_passphrase(self, passphrase: str) -> None:
        """Only when none exists (19 §4.3): the local command a human runs in a terminal. Afterwards: ``change_passphrase``."""
        check_new_passphrase(passphrase)
        hashed = await asyncio.to_thread(hash_passphrase, passphrase)
        await self.ensure_principal(OWNER.id, "human", "the owner (cockpit)")
        with acting_as(None):
            row = await self._db.fetch_one(
                "INSERT INTO governance.owner_secret (principal_id, passphrase_hash) VALUES (%s, %s)"
                " ON CONFLICT (principal_id) DO NOTHING RETURNING principal_id",
                (OWNER.id, hashed),
            )
        if row is None:
            raise PassphraseAlreadySet("a passphrase is already set: changing it needs the current one")
        logger.info("the owner's passphrase was set")

    async def change_passphrase(self, current: str, new: str) -> None:
        check_new_passphrase(new)
        await self._verify_or_refuse(OWNER, "POST /api/governance/passphrase", "/api/governance/passphrase", current)
        hashed = await asyncio.to_thread(hash_passphrase, new)
        with acting_as(None):
            await self._db.execute(
                "UPDATE governance.owner_secret SET passphrase_hash = %s, updated_at = now() WHERE principal_id = %s",
                (hashed, OWNER.id),
            )
        logger.info("the owner's passphrase was changed")

    # ------------------------------------------------------------------------------------------ gestures
    async def _refusals_in_window(self, principal_id: str) -> int:
        value = await self._db.fetch_value(
            "SELECT count(*) FROM governance.human_gesture WHERE principal_id = %s AND outcome = 'refused'"
            " AND issued_at > now() - %s",
            (principal_id, LOCK_WINDOW),
        )
        return int(value or 0)

    async def _record(
        self, principal: Principal, op: str, target: str, payload: str, outcome: str, reason: str | None
    ) -> Any:
        return await self._db.fetch_one(
            "INSERT INTO governance.human_gesture (gesture_id, principal_id, op, target, payload_sha256, outcome, reason, expires_at)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, now() + %s) RETURNING gesture_id, expires_at",
            (new_platform_id("ges"), principal.id, op, target, payload, outcome, reason, GESTURE_LIFETIME),
        )

    async def _verify_or_refuse(
        self, principal: Principal, op: str, target: str, passphrase: str, payload_sha256: str = "0" * 64
    ) -> None:
        if principal.kind != "human":
            raise CapabilityMissing("a strengthened gesture is a human's: no agent or service makes one")
        with acting_as(None):
            await self.ensure_principal(principal.id, "human")
            if await self._refusals_in_window(principal.id) >= LOCK_AFTER_REFUSALS:
                raise GestureLocked(
                    f"{LOCK_AFTER_REFUSALS} wrong passphrases in {LOCK_WINDOW.total_seconds() / 60:g} minutes: wait, then try again"
                )
            stored = await self._db.fetch_value(
                "SELECT passphrase_hash FROM governance.owner_secret WHERE principal_id = %s", (OWNER.id,)
            )
            if stored is None:
                raise PassphraseNotSet(
                    "no passphrase is set: run `python -m trading_os governance set-passphrase` in a terminal first"
                )
            if not await asyncio.to_thread(verify_passphrase, passphrase, stored):
                await self._record(principal, op, target, payload_sha256, "refused", "wrong passphrase")
                raise GestureInvalid("wrong passphrase")

    async def create_gesture(
        self, principal: Principal, *, op: str, target: str, payload_sha256: str, passphrase: str
    ) -> GestureProof:
        if not _SHA256.match(payload_sha256):
            raise ValidationFailed(
                "payloadSha256 is the SHA-256 of the exact request body, 64 lowercase hex characters"
            )
        await self._verify_or_refuse(principal, op, target, passphrase, payload_sha256)
        with acting_as(None):
            row = await self._record(principal, op, target, payload_sha256, "verified", None)
        logger.info("gesture %s verified for %s %s", row["gesture_id"], op, target)
        return GestureProof(row["gesture_id"], row["expires_at"])

    async def consume_gesture(
        self, gesture_id: str | None, principal: Principal, *, op: str, target: str, payload_sha256: str
    ) -> str:
        """The proof is for this act, by this human, unexpired, and unused — then it is used. Returns the gesture's id."""
        if not gesture_id:
            raise GestureRequired(
                f"{op} needs a strengthened gesture: the passphrase, through POST /api/governance/gestures"
            )
        with acting_as(None):
            async with self._db.transaction() as conn:
                cursor = await conn.execute(
                    "SELECT principal_id, op, target, payload_sha256, outcome, expires_at > now() AS fresh"
                    " FROM governance.human_gesture WHERE gesture_id = %s",
                    (gesture_id,),
                )
                row = await cursor.fetchone()
                if (
                    row is None
                    or row["outcome"] != "verified"
                    or row["principal_id"] != principal.id
                    or (row["op"], row["target"], row["payload_sha256"]) != (op, target, payload_sha256)
                ):
                    raise GestureInvalid("this proof is not one for this act")
                if not row["fresh"]:
                    raise GestureExpired("this proof has expired: make the gesture again")
                try:
                    await conn.execute(
                        "INSERT INTO governance.gesture_use (gesture_id, used_by_op) VALUES (%s, %s)", (gesture_id, op)
                    )
                except psycopg.errors.UniqueViolation:
                    raise GestureInvalid("this proof was already used: a gesture serves one act") from None
        return gesture_id

    async def recent_gestures(self, limit: int = 50) -> list[GestureView]:
        with acting_as(None):
            rows = await self._db.fetch_all(
                "SELECT g.gesture_id, g.principal_id, g.op, g.target, g.outcome, g.reason, g.issued_at, g.expires_at, u.used_at"
                " FROM governance.human_gesture g LEFT JOIN governance.gesture_use u USING (gesture_id)"
                " ORDER BY g.issued_at DESC LIMIT %s",
                (limit,),
            )
        return [GestureView(**r) for r in rows]

    # ------------------------------------------------------------------------------------------ tokens
    async def issue_token(
        self,
        *,
        name: str,
        kind: PrincipalKind,
        capabilities: list[str],
        lifetime: timedelta,
        issued_by: Principal,
        gesture_id: str | None,
    ) -> IssuedToken:
        if issued_by.kind != "human":
            raise CapabilityMissing("only a human issues a token")
        if not _PRINCIPAL_NAME.match(name):
            raise ValidationFailed("a principal's name is 2 to 41 lowercase letters, digits, '.', '_' or '-'")
        if not timedelta(0) < lifetime <= MAX_TOKEN_LIFETIME:
            raise ValidationFailed(f"a token lives at most {MAX_TOKEN_LIFETIME.days} days")
        granted = assert_grantable(kind, capabilities)
        principal_id = f"{kind}:{name}"
        await self.ensure_principal(principal_id, kind, name)
        token = new_token()
        caps = sorted(c.value for c in granted)
        with acting_as(None):
            row = await self._db.fetch_one(
                "INSERT INTO governance.capability_token (token_id, principal_id, token_sha256, capabilities, expires_at, issued_by,"
                " issued_gesture_id) VALUES (%s, %s, %s, %s, now() + %s, %s, %s) RETURNING token_id, expires_at",
                (new_platform_id("tok"), principal_id, token_digest(token), caps, lifetime, issued_by.id, gesture_id),
            )
        assert row is not None
        logger.info("token %s issued to %s (%s)", row["token_id"], principal_id, ", ".join(caps))
        return IssuedToken(row["token_id"], token, principal_id, tuple(caps), row["expires_at"])

    async def resolve_token(self, token: str) -> Principal | None:
        """The principal a presented token stands for — or ``None`` (unknown, revoked, expired, or its principal disabled)."""
        if not looks_like_a_token(token):
            return None
        with acting_as(None):
            row = await self._db.fetch_one(
                "SELECT p.principal_id, p.kind, t.capabilities FROM governance.capability_token t"
                " JOIN governance.principal p USING (principal_id)"
                " WHERE t.token_sha256 = %s AND t.revoked_at IS NULL AND t.expires_at > now() AND p.disabled_at IS NULL",
                (token_digest(token),),
            )
        if row is None or row["kind"] not in ("agent", "service"):
            return None
        known = {c.value for c in Capability}
        return Principal(
            row["kind"], row["principal_id"], frozenset(Capability(c) for c in row["capabilities"] if c in known)
        )

    async def revoke_token(self, token_id: str, *, by: Principal, reason: str) -> bool:
        with acting_as(None):
            row = await self._db.fetch_one(
                "UPDATE governance.capability_token SET revoked_at = now(), revoked_by = %s, revoked_reason = %s"
                " WHERE token_id = %s AND revoked_at IS NULL RETURNING token_id",
                (by.id, reason.strip() or "revoked", token_id),
            )
        if row is not None:
            logger.info("token %s revoked by %s", token_id, by.id)
        return row is not None

    async def list_tokens(self) -> list[TokenView]:
        with acting_as(None):
            rows = await self._db.fetch_all(
                "SELECT token_id, principal_id, capabilities, issued_at, expires_at, issued_by, revoked_at, revoked_by"
                " FROM governance.capability_token ORDER BY issued_at DESC"
            )
        return [TokenView(**{**r, "capabilities": tuple(r["capabilities"])}) for r in rows]
