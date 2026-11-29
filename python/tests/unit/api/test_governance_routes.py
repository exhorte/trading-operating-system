"""Principals, capabilities and gestures through the real application (lot C6, ADR 0052)."""

from __future__ import annotations

import json
from datetime import timedelta

import httpx
import pytest

from tests.support.api import BASE, ORIGIN, Api
from trading_os.governance.principals import OWNER

pytestmark = pytest.mark.db


async def agent_client(api: Api, *capabilities: str) -> tuple[httpx.AsyncClient, str, str]:
    issued = await api.app.state.governance.issue_token(
        name="probe",
        kind="agent",
        capabilities=list(capabilities),
        lifetime=timedelta(days=1),
        issued_by=OWNER,
        gesture_id=None,
    )
    client = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api.app, raise_app_exceptions=False),
        base_url=BASE,
        headers={"Authorization": f"Bearer {issued.token}"},  # no Origin: an agent is not a browser
    )
    return client, issued.token, issued.token_id


async def test_an_agent_is_itself_and_its_statements_run_under_the_agent_role(api: Api) -> None:
    client, _, _ = await agent_client(api, "read:system")
    async with client:
        me = await client.get("/api/governance/whoami")
        assert me.status_code == 200, me.text
        assert me.json() | {"capabilities": None} == {
            "principalId": "agent:probe", "kind": "agent", "capabilities": None, "databaseRole": "tradingos_agent",
        }  # fmt: skip
    owner = (await api.get("/api/governance/whoami")).json()
    assert owner["principalId"] == "human:owner" and owner["databaseRole"] != "tradingos_agent"


async def test_an_agent_gets_nothing_its_token_does_not_say_and_never_money(api: Api) -> None:
    client, _, _ = await agent_client(api, "read:system")
    async with client:
        for method, path, body in (
            ("GET", "/api/accounts", None),  # read:finance: not in this token
            ("POST", "/api/risk/lockouts", {"reason": "agent"}),  # finance:halt: never an agent's
            (
                "POST",
                "/api/governance/gestures",
                {"op": "x", "target": "y", "payloadSha256": "a" * 64, "passphrase": "z"},
            ),
        ):
            refused = await client.request(method, path, json=body)
            assert refused.status_code == 403 and refused.json()["code"] == "capability_missing", (path, refused.text)


async def test_a_web_page_cannot_use_an_agent_token_and_a_revoked_one_is_refused(api: Api) -> None:
    client, token, token_id = await agent_client(api, "read:system")
    async with client:
        foreign = await client.get("/api/governance/whoami", headers={"Origin": "https://evil.example"})
        assert foreign.status_code == 403 and foreign.json()["code"] == "origin_refused"
        await api.app.state.governance.revoke_token(token_id, by=OWNER, reason="test")
        revoked = await client.get("/api/governance/whoami")
        assert revoked.status_code == 403 and revoked.json()["code"] == "agent_token_refused"
    assert token not in revoked.text


async def test_new_rules_need_a_gesture_for_this_very_body_used_once(api: Api) -> None:
    account = api.core.account
    assert account is not None
    path = f"/api/accounts/{account.id}/rules"
    rules = (await api.get(path)).json()["resolution"]["rules"]
    rules["riskProfile"]["maxRiskPerTradePercent"] = 0.5
    without = await api.post(path, rules)
    assert without.status_code == 403 and without.json()["code"] == "gesture_required"

    raw = json.dumps(rules).encode("utf-8")
    proof = (await api.gesture("POST", "/api/accounts/{account_id}/rules", path, raw)).json()["gestureId"]
    headers = {"Content-Type": "application/json", "X-TradingOS-Gesture": proof}
    other_body = json.dumps({**rules, "maxTradesPerDay": 1}).encode("utf-8")
    tampered = await api.client.post(path, content=other_body, headers=headers)
    assert tampered.status_code == 403 and tampered.json()["code"] == "gesture_invalid"  # the proof is for another body
    done = await api.client.post(path, content=raw, headers=headers)
    assert done.status_code == 201, done.text
    replayed = await api.client.post(path, content=raw, headers=headers)
    assert replayed.status_code == 403 and replayed.json()["code"] == "gesture_invalid"


async def test_the_api_lists_and_revokes_grants_but_never_shows_a_token(api: Api) -> None:
    client, token, grant_id = await agent_client(api, "read:system")
    await client.aclose()
    listed = await api.get("/api/governance/tokens")
    assert listed.status_code == 200 and token not in listed.text
    assert [(g["id"], g["principalId"]) for g in listed.json()] == [(grant_id, "agent:probe")]
    revoked = await api.post(f"/api/governance/tokens/{grant_id}/revoke", {"reason": "done"})
    assert revoked.status_code == 200 and revoked.json() == {"revoked": True}
    assert ORIGIN  # the cockpit's client carries its Origin, the agent's does not
