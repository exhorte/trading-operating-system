"""The account state routes (ADR 0044, lot K1): AUTONOMOUS or HALTED — the brake a person pulls, and the way out, a strengthened gesture.
The ladder's routes answer 410 and name what replaced them; ``/api/autonomy/halt`` stays as an alias of the brake."""

from __future__ import annotations

from typing import Any

import pytest

from tests.support.api import Api, create_second
from trading_os.shared.errors import Unavailable

pytestmark = pytest.mark.db

RESUME = "/api/accounts/{account_id}/resume"


def account_id(api: Api) -> str:
    assert api.core.account is not None
    return api.core.account.id


async def state_of(api: Api) -> str:
    return str((await api.get(f"/api/accounts/{account_id(api)}/state")).json()["state"])


# ------------------------------------------------------------------------------------------------------ reading


async def test_the_state_is_autonomous_and_says_why_the_entries_wait(api: Api) -> None:
    body = (await api.get(f"/api/accounts/{account_id(api)}/state")).json()
    assert body["state"] == "AUTONOMOUS" and body["status"]["state"] == "AUTONOMOUS" and body["stateReason"] is None
    assert body["activeAccountId"] == account_id(api) and body["realMoney"] is False
    assert isinstance(body["entriesPermitted"], bool) and body["entriesReason"] and "readiness" in body
    assert not {"mode", "ceiling", "effectiveMode", "leaseUntil"} & set(body)
    legacy = (await api.get("/api/autonomy/state")).json()  # an older cockpit reads the same thing
    assert legacy["state"] == "AUTONOMOUS"


async def test_another_account_than_the_active_one_is_refused(api: Api) -> None:
    await create_second(api)
    for response in (
        await api.get("/api/accounts/exness-1000002/state"),
        await api.post("/api/accounts/exness-1000002/halt", {}),
    ):
        assert response.status_code == 409 and response.json()["code"] == "not_active_account"
    assert await state_of(api) == "AUTONOMOUS"


# ------------------------------------------------------------------------------------------------------ the brake


async def test_the_emergency_stop_halts_tells_the_agent_and_locks_the_active_account(api: Api) -> None:
    response = await api.post(f"/api/accounts/{account_id(api)}/halt", {"reason": "test stop"})
    body = response.json()
    assert response.status_code == 200 and body["state"]["state"] == "HALTED"
    assert "test stop" in body["state"]["haltedReason"]
    assert body["killSwitch"]["reason"] == "Kill switch manuel" and body["killSwitch"]["until"] is None
    assert body["warnings"] == []
    assert api.core.link.halts and api.core.link.halts[0][1] == "test stop"  # the execution agent was told to stop

    ledger = (await api.get("/api/risk/lockouts")).json()
    assert ledger["active"]["lockoutId"] == body["killSwitch"]["lockoutId"]
    assert (await api.get("/api/risk/can-i-trade")).json()["decision"] == "DENIED"


async def test_halting_twice_is_halting_once(api: Api) -> None:
    path = f"/api/accounts/{account_id(api)}/halt"
    first = (await api.post(path, {})).json()
    second = (await api.post(path, {"reason": "pressed again"})).json()
    assert second["state"]["haltedReason"] == first["state"]["haltedReason"]  # the first reason stands
    assert second["killSwitch"]["lockoutId"] == first["killSwitch"]["lockoutId"]  # one lockout, not two


async def test_the_old_halt_route_is_an_alias_of_the_brake(api: Api) -> None:
    response = await api.post("/api/autonomy/halt", {"reason": "old cockpit"})
    assert response.status_code == 200 and response.json()["state"]["state"] == "HALTED"
    assert await state_of(api) == "HALTED"


async def test_the_halt_stands_even_when_the_lockout_cannot_be_recorded(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def down(*args: object, **kwargs: object) -> None:
        raise Unavailable("database unavailable", code="database_unavailable")

    monkeypatch.setattr(api.core.c.repos.risk, "open_lockout", down)
    response = await api.post(f"/api/accounts/{account_id(api)}/halt", {})
    body = response.json()
    assert response.status_code == 200 and body["state"]["state"] == "HALTED"  # the cut does not wait for the database
    assert body["killSwitch"] is None and "could not be recorded" in body["warnings"][0]


@pytest.mark.parametrize(
    "body", [{"reason": ""}, {"reason": "x" * 201}, {"why": "because"}], ids=["empty", "long", "field"]
)
async def test_a_malformed_halt_is_refused_before_anything_is_cut(api: Api, body: dict[str, Any]) -> None:
    assert (await api.post(f"/api/accounts/{account_id(api)}/halt", body)).status_code == 422
    assert await state_of(api) == "AUTONOMOUS"


# ------------------------------------------------------------------------------------------------------ the way out


async def test_a_halt_is_left_only_by_a_strengthened_gesture_and_lands_on_autonomous(api: Api) -> None:
    await api.post(f"/api/accounts/{account_id(api)}/halt", {})
    path = f"/api/accounts/{account_id(api)}/resume"
    bare = await api.post(path, {"reason": "looked at it"})
    assert bare.status_code in {401, 403} and await state_of(api) == "HALTED"  # no gesture, nothing moves

    api.core.h.clock.advance(hours=3)
    await api.core.cycle()
    assert await state_of(api) == "HALTED", "nothing in the core resumes on its own"

    resumed = await api.post_with_gesture(RESUME, path, {"reason": "looked at it"})
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["state"] == "AUTONOMOUS" and resumed.json()["status"]["haltedReason"] is None
    assert api.core.c.autopilot.status().active


# ------------------------------------------------------------------------------------------------------ the ladder is gone


@pytest.mark.parametrize(
    ("method", "path"),
    [("post", "/api/autonomy/arm"), ("post", "/api/autonomy/renew"), ("post", "/api/autonomy/disarm"),
     ("get", "/api/autonomy/promotion")],
)  # fmt: skip
async def test_the_ladder_routes_answer_gone_and_name_their_replacement(api: Api, method: str, path: str) -> None:
    response = await (api.post(path, {"target": "ARMED"}) if method == "post" else api.get(path))
    body = response.json()
    assert response.status_code == 410 and body["code"] == "gone" and body["details"]["replacement"]
    assert await state_of(api) == "AUTONOMOUS"
