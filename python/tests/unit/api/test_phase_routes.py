"""The read routes added by the mission phases: the Guardian (ADR 0025), why no trade (ADR 0028) — the promotion report (ADR 0027) is gone with ADR 0044."""

from __future__ import annotations

import pytest

from tests.support.api import Api, open_api
from tests.support.harness import Harness

pytestmark = pytest.mark.db


async def test_the_guardian_report_is_there_before_its_first_cycle(api: Api) -> None:
    body = (await api.get("/api/guardian")).json()
    assert body["ran"] is False and body["actions"] == [] and body["verdict"]["flattenAll"] is False


async def test_the_guardian_report_follows_the_cycle(api: Api) -> None:
    await api.core.c.positions.poll(api.core.account.id)  # type: ignore[union-attr]
    await api.core.c.guardian.run()
    body = (await api.get("/api/guardian")).json()
    assert body["ran"] is True and body["accountId"] == api.core.account.id  # type: ignore[union-attr]
    assert body["recovery"].startswith("core started")


async def test_the_promotion_report_is_gone(api: Api) -> None:
    """ADR 0044: no ladder, so no climb to advise on."""
    response = await api.get("/api/autonomy/promotion")
    assert response.status_code == 410 and response.json()["code"] == "gone"


async def test_why_no_trade_names_the_state(api: Api) -> None:
    body = (await api.get("/api/why-no-trade")).json()
    assert body["headline"] and body["state"] == "AUTONOMOUS"
    assert {"state", "reasons", "opportunities", "evaluations", "evaluatedAt"} <= set(body) and "ceiling" not in body


async def test_why_no_trade_names_a_halt_first(h: Harness) -> None:
    async with open_api(h, halted=True) as api:
        body = (await api.get("/api/why-no-trade")).json()
        assert body["reasons"][0]["source"] == "state" and body["realOrdersPossible"] is False
