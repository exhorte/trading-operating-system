"""The account's state (ADR 0044): AUTONOMOUS or HALTED — the brake a person pulls, and the way out, which is a strengthened gesture.

One state per process until the deployments (G3): both routes refuse any account other than the active one. Nothing here sends an order.
"""

from __future__ import annotations

from fastapi import APIRouter

from trading_os.api.routes.governance import Gesture
from trading_os.api.schemas.account_state import HaltRequest, HaltResult, ResumeRequest
from trading_os.app.container import Container
from trading_os.app.dependencies import Core
from trading_os.domain.account_state.overview import AccountStateOverview
from trading_os.shared.errors import TradingOsError

router = APIRouter(prefix="/api/accounts", tags=["account_state"])


async def halt_active(c: Container, reason: str) -> HaltResult:
    """Cut the state, the entries and the execution agent's kill switch, and lock the active account (the Risk Engine's record)."""
    c.autopilot.pause("a person halted the system")
    halted = await c.account_state.halt(reason, actor="user")
    lockout = None
    warnings: list[str] = []
    account_id = c.accounts.active_account_id
    if account_id is not None:
        try:
            lockout = await c.risk.engage_kill_switch(account_id)
        except TradingOsError as error:  # the database is down, say: the halt stands, the record is missing — say so
            warnings.append(f"the kill-switch lockout could not be recorded: {error.safe_message}")
    return HaltResult(state=halted, kill_switch=lockout, warnings=warnings)


@router.get(
    "/{account_id}/state", response_model=AccountStateOverview, summary="AUTONOMOUS or HALTED, and why the entries wait"
)
async def state(account_id: str, c: Core) -> AccountStateOverview:
    await c.account_state.check_halt_target(account_id)
    return await c.account_state.overview()


@router.post(
    "/{account_id}/halt", response_model=HaltResult,
    summary="Emergency stop of the active account: no new entry, the agent's kill switch pulled. Exits by a person stay open",
)  # fmt: skip
async def halt(account_id: str, body: HaltRequest, c: Core) -> HaltResult:
    await c.account_state.check_halt_target(account_id)
    return await halt_active(c, body.reason)


@router.post(
    "/{account_id}/resume", response_model=AccountStateOverview,
    summary="Lift the halt — and let a real account trade in this process. A strengthened gesture (the passphrase)",
)  # fmt: skip
async def resume(account_id: str, body: ResumeRequest, c: Core, gesture: Gesture) -> AccountStateOverview:
    await c.account_state.resume(account_id, actor=f"user, gesture {gesture}")
    c.autopilot.resume()
    return await c.account_state.overview()
