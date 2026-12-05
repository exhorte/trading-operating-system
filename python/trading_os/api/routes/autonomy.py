"""The routes of the retired autonomy ladder (ADR 0044, lot K1). They stay until lot J1 so an older cockpit gets an answer, not a 404:

* ``GET /state`` answers the account's state (``AUTONOMOUS`` or ``HALTED``);
* ``POST /halt`` is an alias of ``POST /api/accounts/{id}/halt`` for the active account;
* ``arm``, ``renew``, ``disarm`` and ``promotion`` answer ``410 gone`` with the path that replaced them.
"""

from __future__ import annotations

from fastapi import APIRouter

from trading_os.api.routes.account_state import halt_active
from trading_os.api.schemas.account_state import HaltRequest, HaltResult
from trading_os.app.dependencies import Core
from trading_os.domain.account_state.overview import AccountStateOverview
from trading_os.shared.errors import Gone

router = APIRouter(prefix="/api/autonomy", tags=["autonomy"])

RESUME = "POST /api/accounts/{accountId}/resume"
HALT = "POST /api/accounts/{accountId}/halt"


def _gone(what: str, replacement: str) -> Gone:
    return Gone(
        f"{what} is retired: the account is AUTONOMOUS or HALTED (ADR 0044)", code="gone",
        details={"replacement": replacement},
    )  # fmt: skip


@router.get(
    "/state", response_model=AccountStateOverview, summary="The account's state (AUTONOMOUS or HALTED) — kept until J1"
)
async def state(c: Core) -> AccountStateOverview:
    return await c.account_state.overview()


@router.get("/promotion", status_code=410, summary="Retired (ADR 0044): there is no ladder to climb")
async def promotion() -> None:
    raise _gone("the promotion report", "GET /api/accounts/{accountId}/state")


@router.post("/arm", status_code=410, summary=f"Retired (ADR 0044): {RESUME}")
async def arm() -> None:
    raise _gone("arming", RESUME)


@router.post("/renew", status_code=410, summary=f"Retired (ADR 0044): there is no lease; {RESUME}")
async def renew() -> None:
    raise _gone("renewing the ARMED window", RESUME)


@router.post("/disarm", status_code=410, summary=f"Retired (ADR 0044): {HALT}")
async def disarm() -> None:
    raise _gone("disarming", HALT)


@router.post("/halt", response_model=HaltResult, summary=f"Alias of {HALT} for the active account — kept until J1")
async def halt(body: HaltRequest, c: Core) -> HaltResult:
    return await halt_active(c, body.reason)
