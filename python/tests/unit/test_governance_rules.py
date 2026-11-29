"""Governance rules without a database (lot C6, ADR 0052): the deny list, the passphrase hash, the tokens."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from trading_os.governance.capabilities import (
    AGENT_DENIED,
    AGENT_DENIED_PREFIXES,
    Capability,
    NotGrantable,
    assert_grantable,
    is_denied_to_agents,
)
from trading_os.governance.passphrase import WeakPassphrase, check_new_passphrase, hash_passphrase, verify_passphrase
from trading_os.governance.principals import OWNER, CapabilityMissing, Principal, database_role, require
from trading_os.governance.tokens import looks_like_a_token, new_token, token_digest

MIGRATION = Path(__file__).resolve().parents[2] / "trading_os/infrastructure/database/migrations/0009_governance.sql"


def test_no_agent_ever_holds_a_financial_an_authorizing_or_a_governing_capability() -> None:
    for capability in Capability:
        denied = is_denied_to_agents(capability.value)
        if capability.value.startswith(("finance:", "authorize:", "governance:")):
            assert denied, capability
    assert not is_denied_to_agents("read:finance") and not is_denied_to_agents("deploy:stop")
    with pytest.raises(NotGrantable, match="authorize:live"):
        assert_grantable("agent", ["read:platform", "authorize:live"])
    with pytest.raises(NotGrantable, match="strategy:approve"):
        assert_grantable("agent", ["strategy:approve"])
    assert assert_grantable("agent", ["research:run", "read:platform"]) == {
        Capability.RESEARCH_RUN,
        Capability.READ_PLATFORM,
    }
    with pytest.raises(NotGrantable, match="unknown capability"):
        assert_grantable("agent", ["root"])
    with pytest.raises(NotGrantable, match="the human acts through the cockpit"):
        assert_grantable("human", ["read:platform"])


def test_the_deny_list_is_the_same_in_the_code_and_in_the_database() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")
    denied = re.search(r"agent_denied_capabilities\(\).*?ARRAY\[(.*?)\]", sql, re.S)
    prefixes = re.search(r"agent_denied_prefixes\(\).*?ARRAY\[(.*?)\]", sql, re.S)
    assert denied is not None and prefixes is not None
    assert {s.strip().strip("'") for s in denied.group(1).split(",")} == {c.value for c in AGENT_DENIED}
    assert tuple(s.strip().strip("'") for s in prefixes.group(1).split(",")) == AGENT_DENIED_PREFIXES


def test_the_owner_holds_everything_and_an_agent_only_its_token() -> None:
    require(OWNER, Capability.FINANCE_RULES_WRITE)
    agent = Principal("agent", "agent:a1", frozenset({Capability.READ_PLATFORM}))
    require(agent, Capability.READ_PLATFORM)
    with pytest.raises(CapabilityMissing):
        require(agent, Capability.FINANCE_HALT)
    with pytest.raises(CapabilityMissing):
        require(None, Capability.READ_PLATFORM)
    assert database_role(agent) == ("tradingos_agent", {"tradingos.principal_id": "agent:a1"})
    assert database_role(OWNER) is None


def test_a_passphrase_is_hashed_with_its_parameters_and_checked_in_constant_time() -> None:
    stored = hash_passphrase("une phrase assez longue", n=2**10)
    assert stored.startswith("scrypt$1024$8$1$") and "une phrase" not in stored
    assert verify_passphrase("une phrase assez longue", stored)
    assert not verify_passphrase("une phrase assez longuE", stored)
    assert not verify_passphrase("x", "argon2$whatever")
    assert hash_passphrase("une phrase assez longue", n=2**10) != stored  # salted
    for weak in ("court", "aaaaaaaaaaaaaaaa"):
        with pytest.raises(WeakPassphrase):
            check_new_passphrase(weak)


def test_a_token_is_random_recognisable_and_kept_only_as_a_digest() -> None:
    a, b = new_token(), new_token()
    assert a != b and looks_like_a_token(a) and not looks_like_a_token("test-cockpit-token-0123456789abcdef")
    assert re.fullmatch(r"[0-9a-f]{64}", token_digest(a)) and token_digest(a) != token_digest(b)
