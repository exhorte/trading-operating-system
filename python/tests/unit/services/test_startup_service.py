"""« Démarrer le système » (ADR 0034) against a whole core: the thirteen stages and what each says, the verification that climbs nothing
since ADR 0044 (the account is AUTONOMOUS or HALTED), and the conditions the entries wait for.

Nothing here sends an order: the execution agent is a scripted double and the broker a simulated terminal."""

from __future__ import annotations

import pytest

from tests.support.core import Core, make_core
from tests.support.harness import Harness
from trading_os.domain.account_state.state import AccountState
from trading_os.domain.accounts.models import Environment
from trading_os.domain.system.startup import (
    REAL_ACCOUNT_BANNER,
    StartupRunState,
    StartupStage,
    StartupStageState,
    StartupStatus,
)
from trading_os.infrastructure.database.pool import Database
from trading_os.services.startup import STAGE_LABELS, Timings
from trading_os.shared.errors import TradingOsError

pytestmark = pytest.mark.db

CAPS = ("ping", "halt", "close", "cancel", "modify", "limit", "dead_man")


@pytest.fixture
async def h(db: Database) -> Harness:
    return Harness.create(db)


async def make(
    h: Harness,
    *,
    agent: bool = True,
    environment: Environment = Environment.DEMO,
) -> Core:
    core = await make_core(h)
    await core.add_account(environment=environment)
    if agent:
        await core.register_agent(capabilities=CAPS)
    for _ in range(2):
        h.clock.advance(seconds=2)
        await core.cycle(agent_beats=agent)
    core.c.startup._timings = Timings(agent_wait_s=0, market_wait_s=0, step_s=0)  # no real waiting in a test
    return core


async def start(core: Core) -> StartupStatus:
    await core.c.startup.begin()
    await core.c.startup.join()
    core.h.clock.advance(
        seconds=3
    )  # the readiness the screen reads is at most a couple of seconds old: let it be re-read
    return await core.c.startup.status()


def stage(status: StartupStatus, stage_id: str) -> StartupStage:
    return next(s for s in status.stages if s.stage_id == stage_id)


def check(status: StartupStatus, check_id: str):  # type: ignore[no-untyped-def]
    return next(c for c in status.checks if c.check_id == check_id)


# ------------------------------------------------------------------------------------------------------ before anything


async def test_before_starting_the_thirteen_stages_are_listed_and_a_demo_account_is_autonomous(h: Harness) -> None:
    core = await make(h)
    status = await core.c.startup.status()
    assert [s.stage_id for s in status.stages] == list(STAGE_LABELS) and len(status.stages) == 13
    assert [s.order for s in status.stages] == list(range(1, 14))
    assert status.state is AccountState.AUTONOMOUS and not status.halted and status.can_start and not status.can_resume
    assert stage(status, "application").state is StartupStageState.RUNNING
    assert stage(status, "database").state is StartupStageState.RUNNING
    assert stage(status, "account_state").state is StartupStageState.RUNNING
    assert len(status.checks) == 22 and {c.source for c in status.checks} == {"readiness", "startup"}
    assert check(status, "account_autonomous").ok


async def test_without_any_account_the_status_says_so_and_nothing_is_green(h: Harness) -> None:
    core = await make_core(h)
    status = await core.c.startup.status()
    assert stage(status, "account").state is StartupStageState.FAILED and status.account is None
    assert "account" in status.blockers and not status.entries_authorized
    await core.c.startup.begin()
    await core.c.startup.join()
    run = (await core.c.startup.status()).run
    assert run is not None and run.state is StartupRunState.BLOCKED and run.blocked_on == ["account"]


# ------------------------------------------------------------------------------------------------------ starting


async def test_starting_verifies_and_reconciles_and_climbs_nothing(h: Harness) -> None:
    core = await make(h)
    assert core.account is not None
    before = core.c.reconciliation.last_success_at(core.account.id)
    h.clock.advance(seconds=1)
    status = await start(core)

    assert status.run is not None and status.run.state is StartupRunState.DONE, status.run
    assert status.run.account_state is AccountState.AUTONOMOUS
    after = core.c.reconciliation.last_success_at(core.account.id)
    assert after is not None and (before is None or after > before)  # forced on purpose, not left to the 15-second job
    assert stage(status, "account_state").state is StartupStageState.RUNNING
    assert stage(status, "trading").state is StartupStageState.RUNNING
    assert status.checks_green and status.entries_authorized and status.blockers == []
    assert core.link.lines == []  # starting sends nothing, ever


async def test_a_second_press_while_running_returns_the_same_run(h: Harness) -> None:
    core = await make(h)
    first = await core.c.startup.begin()
    second = await core.c.startup.begin()
    assert first.run_id == second.run_id
    await core.c.startup.join()


# ------------------------------------------------------------------------------------------------------ what blocks


async def test_a_database_that_does_not_answer_blocks_the_start(h: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
    core = await make(h)

    async def down() -> bool:
        return False

    monkeypatch.setattr(core.h.db, "ping", down)
    status = await start(core)
    assert (
        status.run is not None and status.run.state is StartupRunState.BLOCKED and status.run.blocked_on == ["database"]
    )
    assert stage(status, "database").state is StartupStageState.FAILED


async def test_a_terminal_not_connected_to_its_server_blocks_the_start(h: Harness) -> None:
    core = await make(h)
    core.terminal.terminal_connected = False
    status = await start(core)
    assert (
        status.run is not None and status.run.state is StartupRunState.BLOCKED and status.run.blocked_on == ["terminal"]
    )


async def test_an_account_that_cannot_be_connected_blocks_the_start_and_says_why(h: Harness) -> None:
    core = await make(h)
    assert core.account is not None
    await core.c.accounts.disconnect(core.account.id, force=True)
    core.terminal.initialize_fails = True
    status = await start(core)
    assert (
        status.run is not None and status.run.state is StartupRunState.BLOCKED and status.run.blocked_on == ["account"]
    )
    assert "could not be connected" in status.run.message


async def test_starting_connects_the_selected_account_without_any_password(h: Harness) -> None:
    core = await make(h)
    assert core.account is not None
    await core.c.accounts.disconnect(core.account.id, force=True)
    assert core.c.accounts.session(core.account.id) is None
    status = await start(core)
    assert status.run is not None and status.run.state is StartupRunState.DONE
    assert (
        core.c.accounts.session(core.account.id) is not None and await core.c.credentials.has(core.account.id) is False
    )


async def test_the_terminal_on_another_account_blocks_the_start(h: Harness) -> None:
    from trading_os.infrastructure.mt5.fake import FakeAccount

    core = await make(h)
    core.terminal.accounts[7_000_007] = FakeAccount(login=7_000_007, server="Exness-MT5Trial", password="x")
    core.terminal.current_login = 7_000_007
    status = await start(core)
    assert status.run is not None and status.run.state is StartupRunState.BLOCKED and "account" in status.run.blocked_on


async def test_without_an_agent_the_start_is_partial_and_the_entries_wait(h: Harness) -> None:
    core = await make(h, agent=False)
    status = await start(core)
    assert status.run is not None and status.run.state is StartupRunState.PARTIAL
    assert status.run.account_state is AccountState.AUTONOMOUS  # the state does not move: the entries wait
    assert {"heartbeat", "kill_switch_available"} <= set(status.run.blocked_on)
    assert stage(status, "agent").state is StartupStageState.FAILED and not status.entries_authorized
    assert stage(status, "trading").state is StartupStageState.DEGRADED


async def test_an_account_whose_trading_is_switched_off_is_degraded_and_says_so(h: Harness) -> None:
    core = await make(h)
    assert core.account is not None
    await core.c.accounts.set_trading_enabled(core.account.id, False)
    status = await core.c.startup.status()
    assert stage(status, "account").state is StartupStageState.DEGRADED and status.account is not None
    assert status.account.trading_enabled is False


async def test_stale_market_data_holds_the_entries_back_and_degrades_its_stage(
    h: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    core = await make(h)
    monkeypatch.setattr(core.c.market, "feed_status", lambda account_id, now: (False, "last new quote 95s ago"))
    status = await start(core)
    assert (
        status.run is not None
        and status.run.state is StartupRunState.PARTIAL
        and "market_data_fresh" in status.run.blocked_on
    )
    assert stage(status, "market_data").state is StartupStageState.DEGRADED and not status.entries_authorized


async def test_a_risk_engine_that_is_down_holds_the_entries_back(h: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
    core = await make(h)

    async def silent(account_id: str) -> None:
        return None

    monkeypatch.setattr(core.c.risk, "evaluate", silent)
    core.c.risk.last_error = "the risk cycle failed"
    status = await start(core)
    assert (
        status.run is not None
        and status.run.state is StartupRunState.PARTIAL
        and "risk_engine" in status.run.blocked_on
    )
    assert stage(status, "risk").state is StartupStageState.FAILED


async def test_a_guardian_that_does_not_run_holds_the_entries_back(h: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
    core = await make(h)

    async def broken(account_id: str) -> int:
        raise TradingOsError("the guardian cannot run")

    monkeypatch.setattr(core.c.guardian, "guard", broken)
    status = await start(core)
    assert (
        status.run is not None
        and status.run.state is StartupRunState.PARTIAL
        and "guardian_running" in status.run.blocked_on
    )
    assert stage(status, "guardian").state is StartupStageState.DEGRADED and not check(status, "guardian_running").ok


async def test_an_unresolved_unknown_command_holds_the_entries_back(h: Harness) -> None:
    from tests.support.builders import make_command
    from trading_os.domain.execution.commands import CommandState

    core = await make(h)
    assert core.account is not None
    command = make_command("cmd-doubt-1", account_id=core.account.id, state=CommandState.UNKNOWN)
    await h.repos.execution.insert(command, h.clock.now())
    status = await start(core)
    assert status.run is not None and status.run.state is StartupRunState.PARTIAL
    assert not check(status, "no_unknown_commands").ok and "no_unknown_commands" in status.run.blocked_on


async def test_risk_limits_and_the_initial_capital_must_be_loaded(h: Harness) -> None:
    core = await make(h)
    status = await start(core)
    ok = check(status, "risk_limits_loaded")
    assert ok.ok and "daily" in ok.detail and "weekly" in ok.detail and "capital" in ok.detail


# ------------------------------------------------------------------------------------------------------ halted


async def test_a_halted_system_does_not_start_until_a_person_resumes_it(h: Harness) -> None:
    core = await make(h)
    assert core.account is not None
    await core.c.account_state.halt("test", actor="user")
    status = await start(core)
    assert (
        status.run is not None
        and status.run.state is StartupRunState.BLOCKED
        and status.run.blocked_on == ["account_state"]
    )
    assert status.halted and status.state is AccountState.HALTED and not status.can_start and status.can_resume
    assert (
        stage(status, "strategy").state is StartupStageState.HALTED
        and stage(status, "account_state").state is StartupStageState.HALTED
    )
    assert stage(status, "trading").state is StartupStageState.HALTED and not status.entries_authorized
    assert not check(status, "account_autonomous").ok and not check(status, "no_safety_block").ok
    # the guardian keeps watching what is open: halting is not "stop looking"
    assert stage(status, "guardian").state in {StartupStageState.RUNNING, StartupStageState.DEGRADED}

    await core.c.account_state.resume(core.account.id)
    resumed = await start(core)
    assert resumed.run is not None and resumed.run.state is StartupRunState.DONE and resumed.entries_authorized


# ------------------------------------------------------------------------------------------------------ a real account


async def test_a_real_account_shows_the_banner_and_waits_for_a_person_to_resume_it(h: Harness) -> None:
    core = await make(h, environment=Environment.LIVE)
    assert core.account is not None
    status = await core.c.startup.status()
    assert status.real_account and status.real_account_banner == REAL_ACCOUNT_BANNER
    assert status.account is not None and status.account.environment is Environment.LIVE
    assert status.state is AccountState.HALTED and status.can_resume and status.can_start  # the process is not halted

    verified = await start(core)  # verifying is not trading: it runs, and stops at the state
    assert verified.run is not None and verified.run.state is StartupRunState.PARTIAL
    assert verified.run.blocked_on == ["account_state"] and not verified.entries_authorized
    assert "real account" in (verified.halted_reason or "")

    await core.c.account_state.resume(core.account.id, actor="user")  # the route asks for the passphrase
    resumed = await start(core)
    assert resumed.state is AccountState.AUTONOMOUS and resumed.run is not None
    assert resumed.run.state is StartupRunState.DONE and resumed.entries_authorized
    assert core.link.lines == []


# ------------------------------------------------------------------------------------------------------ the configuration screen


async def test_the_account_panel_has_what_the_configuration_screen_needs_and_no_secret(h: Harness) -> None:
    core = await make(h)
    status = await core.c.startup.status()
    panel = status.account
    assert panel is not None
    assert (panel.provider, panel.server, panel.environment.value, panel.currency) == (
        "EXNESS",
        "Exness-MT5Trial",
        "DEMO",
        "USD",
    )
    assert panel.login_masked == "****0001" and panel.connected and panel.status == "CONNECTED"
    assert panel.balance == 10_000 and panel.equity == 10_000 and panel.trading_enabled and panel.agent_connected
    blob = panel.model_dump_json().lower()
    assert "password" not in blob and "1000001" not in panel.login_masked


async def test_the_audit_trail_records_the_start_and_how_it_ended(h: Harness) -> None:
    core = await make(h)
    await start(core)
    types = core.recorder.types()
    assert "system.start_requested" in types and "system.start_finished" in types
    finished = core.recorder.of(__import__("trading_os.domain.events", fromlist=["x"]).SystemStartFinished)[0]
    assert finished.outcome == "done" and finished.state is AccountState.AUTONOMOUS
