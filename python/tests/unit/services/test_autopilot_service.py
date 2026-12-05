"""The pilot (ADR 0043, reduced by ADR 0044) against a whole core: it attaches the active account by itself and runs the start-up — no
ladder to climb any more; it never touches a real-money account; a person who detaches or halts pauses it.

Nothing here sends an order: the execution agent is a scripted double and the broker a simulated terminal."""

from __future__ import annotations

from typing import Any

import pytest

from tests.support.core import Core, make_core
from tests.support.harness import Harness
from trading_os.domain.account_state.state import AccountState
from trading_os.domain.accounts.models import Environment
from trading_os.domain.system.startup import StartupRunState
from trading_os.infrastructure.database.pool import Database
from trading_os.services.startup import Timings

pytestmark = pytest.mark.db

CAPS = ("ping", "halt", "close", "cancel", "modify", "limit", "dead_man")


@pytest.fixture
async def h(db: Database) -> Harness:
    return Harness.create(db)


async def make(h: Harness, *, environment: Environment = Environment.DEMO, **settings: Any) -> Core:
    core = await make_core(h, settings=settings)
    await core.add_account(environment=environment)
    assert core.account is not None
    await core.c.accounts.set_active(core.account.id)
    await core.register_agent(capabilities=CAPS)
    for _ in range(2):
        h.clock.advance(seconds=2)
        await core.cycle()
    core.c.startup._timings = Timings(agent_wait_s=0, market_wait_s=0, step_s=0)  # no real waiting in a test
    return core


async def fly(core: Core, passes: int = 3) -> None:
    """A few passes of the pilot, each followed by what the engine does between two of them."""
    for _ in range(passes):
        await core.c.autopilot.tick()
        await core.c.startup.join()
        core.h.clock.advance(seconds=5)
        await core.cycle()


async def test_it_runs_the_start_up_once_and_then_holds(h: Harness) -> None:
    core = await make(h)
    assert core.c.autopilot.status().active  # ADR 0044: no target to write, it is on
    await fly(core, passes=1)
    run = core.c.startup.last_run
    assert run is not None and run.state is StartupRunState.DONE, core.c.autopilot.status().last_step
    await fly(core, passes=3)
    assert core.c.startup.last_run is run  # held: no second start-up while the account stays attached
    assert core.c.account_state.effective(core.account) is AccountState.AUTONOMOUS


async def test_it_attaches_a_detached_account_without_a_password(h: Harness) -> None:
    core = await make(h)
    assert core.account is not None
    await core.c.accounts.disconnect(core.account.id, force=True)
    assert core.c.accounts.session(core.account.id) is None and core.c.accounts.active_account_id == core.account.id
    await fly(core, passes=1)
    assert core.c.accounts.session(core.account.id) is not None
    assert await core.c.credentials.has(core.account.id) is False
    assert core.c.autopilot.status().last_step.startswith("attached")


async def test_the_ladder_settings_are_read_without_effect(h: Harness) -> None:
    core = await make(h, autopilot_target="OFF", trading_mode="OBSERVE")
    assert core.c.autopilot.status().active
    assert len(core.c.settings.ignored_settings()) == 2


async def test_a_halt_stops_it_and_a_person_who_pauses_it_is_obeyed(h: Harness) -> None:
    core = await make(h)
    assert core.account is not None
    await core.c.account_state.halt("test")
    await fly(core, passes=1)
    assert "halted" in core.c.autopilot.status().last_step and core.c.startup.last_run is None
    await core.c.account_state.resume(core.account.id)
    core.c.autopilot.pause("a person detached the account")
    await fly(core, passes=2)
    assert core.c.startup.last_run is None and core.c.autopilot.status().paused_reason
    core.c.autopilot.resume()
    await fly(core, passes=1)
    assert core.c.startup.last_run is not None


async def test_a_real_money_account_is_never_piloted(h: Harness) -> None:
    core = await make(h, environment=Environment.LIVE)
    await fly(core)
    status = core.c.autopilot.status()
    assert not status.active and "real-money" in (status.paused_reason or "")
    assert core.c.startup.last_run is None
