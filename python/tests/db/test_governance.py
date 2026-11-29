"""Migration 0009 and the governance service against a real PostgreSQL (lot C6, ADR 0052): tokens, the passphrase, the gestures."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from datetime import timedelta

import psycopg
import pytest
from psycopg import errors

from tests.db.test_research_schema import ROLES, as_role
from trading_os.governance import passphrase
from trading_os.governance.capabilities import Capability, NotGrantable
from trading_os.governance.principals import OWNER, CapabilityMissing, Principal
from trading_os.governance.service import (
    GestureExpired,
    GestureInvalid,
    GestureLocked,
    GestureRequired,
    GovernanceService,
    PassphraseAlreadySet,
    PassphraseNotSet,
)
from trading_os.infrastructure.database.pool import Database

pytestmark = pytest.mark.db

PHRASE = "le geste est humain, toujours"
BODY = "a" * 64
ACT = {"op": "POST /api/accounts/{account_id}/rules", "target": "/api/accounts/1/rules", "payload_sha256": BODY}


@pytest.fixture(autouse=True)
def cheap_scrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    """The same function with a smaller cost: the tests check the logic, not the cost."""
    real = passphrase.hash_passphrase
    monkeypatch.setattr("trading_os.governance.service.hash_passphrase", lambda p: real(p, n=2**10))


@pytest.fixture
async def gov(fresh_database_url: str) -> AsyncIterator[GovernanceService]:
    db = Database(fresh_database_url, min_size=1, max_size=3)
    await db.open()
    try:
        yield GovernanceService(db)
    finally:
        await db.close()


@pytest.fixture
def conn(fresh_database_url: str) -> Iterator[psycopg.Connection]:
    with psycopg.connect(fresh_database_url, autocommit=True) as c:
        yield c


# ----- the schema ------------------------------------------------------------------------------------------------------------------
def test_neither_privilege_role_reaches_the_governance_schema(conn: psycopg.Connection) -> None:
    for role in ROLES:
        assert conn.execute(f"SELECT has_schema_privilege('{role}', 'governance', 'USAGE')").fetchone() == (False,)
        with as_role(conn, role), pytest.raises(errors.InsufficientPrivilege):
            conn.execute("SELECT * FROM governance.capability_token")


def test_the_database_refuses_an_agents_token_from_the_deny_list_and_any_edit_of_a_token(
    conn: psycopg.Connection,
) -> None:
    conn.execute("INSERT INTO governance.principal (principal_id, kind) VALUES ('agent:a1', 'agent')")
    insert = (
        "INSERT INTO governance.capability_token (token_id, principal_id, token_sha256, capabilities, expires_at, issued_by)"
        " VALUES (%s, 'agent:a1', %s, %s, now() + interval '1 day', 'human:owner')"
    )
    for n, caps in enumerate((["authorize:live"], ["read:platform", "finance:halt"], ["strategy:approve"])):
        with pytest.raises(errors.CheckViolation):
            conn.execute(insert, (f"tok_bad{n}", f"{n}" * 64, caps))
    conn.execute(insert, ("tok_ok", "b" * 64, ["read:platform"]))
    with pytest.raises(errors.RestrictViolation):
        conn.execute("UPDATE governance.capability_token SET capabilities = '{finance:halt}' WHERE token_id = 'tok_ok'")
    conn.execute(
        "UPDATE governance.capability_token SET revoked_at = now(), revoked_by = 'human:owner' WHERE token_id = 'tok_ok'"
    )
    with pytest.raises(errors.RestrictViolation):  # once
        conn.execute(
            "UPDATE governance.capability_token SET revoked_at = now(), revoked_by = 'x' WHERE token_id = 'tok_ok'"
        )
    with pytest.raises(errors.RestrictViolation):
        conn.execute("DELETE FROM governance.capability_token")
    with pytest.raises(errors.RestrictViolation):
        conn.execute("UPDATE governance.principal SET kind = 'service' WHERE principal_id = 'agent:a1'")
    with pytest.raises(errors.CheckViolation):
        conn.execute("INSERT INTO governance.principal (principal_id, kind) VALUES ('agent:a2', 'human')")


# ----- the passphrase and the gestures -----------------------------------------------------------------------------------------
async def test_no_gesture_without_a_passphrase_and_the_first_one_is_set_once(gov: GovernanceService) -> None:
    assert await gov.passphrase_status() == (False, None)
    with pytest.raises(PassphraseNotSet):
        await gov.create_gesture(OWNER, passphrase=PHRASE, **ACT)
    await gov.set_first_passphrase(PHRASE)
    assert (await gov.passphrase_status())[0]
    with pytest.raises(PassphraseAlreadySet):
        await gov.set_first_passphrase("une autre phrase longue")


async def test_a_gesture_serves_one_act_once_by_its_human(gov: GovernanceService) -> None:
    await gov.set_first_passphrase(PHRASE)
    proof = await gov.create_gesture(OWNER, passphrase=PHRASE, **ACT)
    with pytest.raises(GestureRequired):
        await gov.consume_gesture(None, OWNER, **ACT)
    with pytest.raises(GestureInvalid):  # another act
        await gov.consume_gesture(proof.gesture_id, OWNER, **{**ACT, "target": "/api/accounts/2/rules"})
    with pytest.raises(GestureInvalid):  # another body
        await gov.consume_gesture(proof.gesture_id, OWNER, **{**ACT, "payload_sha256": "b" * 64})
    assert await gov.consume_gesture(proof.gesture_id, OWNER, **ACT) == proof.gesture_id
    with pytest.raises(GestureInvalid, match="already used"):
        await gov.consume_gesture(proof.gesture_id, OWNER, **ACT)
    agent = Principal("agent", "agent:a1", frozenset({Capability.READ_PLATFORM}))
    with pytest.raises(CapabilityMissing):
        await gov.create_gesture(agent, passphrase=PHRASE, **ACT)


async def test_an_expired_proof_is_refused(gov: GovernanceService, fresh_database_url: str) -> None:
    await gov.set_first_passphrase(PHRASE)
    proof = await gov.create_gesture(OWNER, passphrase=PHRASE, **ACT)
    with psycopg.connect(
        fresh_database_url, autocommit=True
    ) as c:  # age it: the row is history, so a copy is made older
        c.execute("ALTER TABLE governance.human_gesture DISABLE TRIGGER human_gesture_append_only")
        c.execute(
            "UPDATE governance.human_gesture SET issued_at = now() - interval '10 minutes', expires_at = now() - interval '8 minutes'"
        )
        c.execute("ALTER TABLE governance.human_gesture ENABLE TRIGGER human_gesture_append_only")
    with pytest.raises(GestureExpired):
        await gov.consume_gesture(proof.gesture_id, OWNER, **ACT)


async def test_five_wrong_passphrases_lock_the_gesture(gov: GovernanceService) -> None:
    await gov.set_first_passphrase(PHRASE)
    for _ in range(5):
        with pytest.raises(GestureInvalid):
            await gov.create_gesture(OWNER, passphrase="pas la bonne phrase", **ACT)
    with pytest.raises(GestureLocked):
        await gov.create_gesture(OWNER, passphrase=PHRASE, **ACT)  # even the right one, for a while
    refused = [g for g in await gov.recent_gestures() if g.outcome == "refused"]
    assert len(refused) == 5 and all(g.reason == "wrong passphrase" for g in refused)


async def test_changing_the_passphrase_needs_the_current_one(gov: GovernanceService) -> None:
    await gov.set_first_passphrase(PHRASE)
    with pytest.raises(GestureInvalid):
        await gov.change_passphrase("pas la bonne phrase", "une nouvelle phrase longue")
    await gov.change_passphrase(PHRASE, "une nouvelle phrase longue")
    await gov.create_gesture(OWNER, passphrase="une nouvelle phrase longue", **ACT)


# ----- tokens ------------------------------------------------------------------------------------------------------------------
async def test_a_token_is_issued_by_a_human_resolved_by_its_digest_and_revoked_once(gov: GovernanceService) -> None:
    issued = await gov.issue_token(
        name="research-01", kind="agent", capabilities=["read:platform", "research:run"],
        lifetime=timedelta(days=30), issued_by=OWNER, gesture_id=None,
    )  # fmt: skip
    principal = await gov.resolve_token(issued.token)
    assert principal is not None and principal.id == "agent:research-01" and principal.kind == "agent"
    assert principal.capabilities == {Capability.READ_PLATFORM, Capability.RESEARCH_RUN}
    assert all(t.token_id != issued.token for t in await gov.list_tokens())
    assert await gov.resolve_token("tosa_" + "x" * 43) is None
    assert await gov.revoke_token(issued.token_id, by=OWNER, reason="test")
    assert not await gov.revoke_token(issued.token_id, by=OWNER, reason="again")
    assert await gov.resolve_token(issued.token) is None
    with pytest.raises(NotGrantable):
        await gov.issue_token(
            name="greedy", kind="agent", capabilities=["finance:rules:write"],
            lifetime=timedelta(days=1), issued_by=OWNER, gesture_id=None,
        )  # fmt: skip
    agent = Principal("agent", "agent:research-01", frozenset({Capability.READ_PLATFORM}))
    with pytest.raises(CapabilityMissing):
        await gov.issue_token(
            name="child", kind="agent", capabilities=["read:platform"],
            lifetime=timedelta(days=1), issued_by=agent, gesture_id=None,
        )  # fmt: skip
