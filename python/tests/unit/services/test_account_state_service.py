"""AccountStateService against a real database (ADR 0044): AUTONOMOUS at start, the halt and the way out of it, a real account held
until a person resumes it in this process, the readiness that gates the entries, and what survives a restart (only the halt)."""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from tests.support.harness import Harness
from tests.unit.services.test_accounts_service import exness, service
from trading_os.domain.account_state.readiness import Fact, ReadinessFacts
from trading_os.domain.account_state.state import AccountState
from trading_os.domain.accounts.models import Account, Environment
from trading_os.domain.events import AccountStateChanged, AutonomyReadinessChanged
from trading_os.infrastructure.database.pool import Database
from trading_os.services.account_state import STATE_KEY, AccountStateService
from trading_os.services.accounts import AccountService
from trading_os.shared.errors import Conflict, Unavailable

pytestmark = pytest.mark.db

S = AccountState


@dataclass
class Facts:
    """A readiness the test drives: name a check in ``broken`` and it fails with that detail."""

    broken: dict[str, str] = field(default_factory=dict)
    explode: bool = False

    async def __call__(self) -> ReadinessFacts:
        if self.explode:
            raise RuntimeError("a bug in a service")
        return ReadinessFacts(
            **{
                name: Fact(ok=name not in self.broken, detail=self.broken.get(name, "ok"))
                for name in ReadinessFacts.model_fields
            }
        )


@dataclass
class Rig:
    h: Harness
    accounts: AccountService
    state: AccountStateService
    account: Account
    facts: Facts
    halts: list[str]


@pytest.fixture
async def h(db: Database) -> Harness:
    return Harness.create(db)


def new_service(h: Harness, accounts: AccountService, facts: Facts, halts: list[str]) -> AccountStateService:
    async def record(reason: str) -> int:
        halts.append(reason)
        return 1

    return AccountStateService(
        repos=h.repos, events=h.events, clock=h.clock, accounts=accounts, readiness=facts, halt_agents=record
    )


async def make(h: Harness, *, environment: Environment = Environment.DEMO) -> Rig:
    accounts = service(h)
    created = await accounts.create(exness(environment=environment))
    await accounts.connect(created.id)
    await accounts.set_active(created.id)
    facts = Facts()
    halts: list[str] = []
    state = new_service(h, accounts, facts, halts)
    await state.start()
    return Rig(h, accounts, state, await accounts.effective(created.id), facts, halts)


def state_of(service_: AccountStateService, account: Account) -> AccountState:
    """Read through a call, so the type checker does not remember an earlier assertion about a value awaits change."""
    return service_.effective(account)


# ------------------------------------------------------------------------------------------------------ the two states


async def test_a_demo_account_starts_autonomous_but_no_entry_goes_before_the_readiness_is_green(h: Harness) -> None:
    rig = await make(h)
    assert state_of(rig.state, rig.account) is S.AUTONOMOUS and not rig.state.halted()
    assert not rig.state.permits_entries()  # never evaluated: fail closed
    await rig.state.tick()
    assert rig.state.permits_entries()
    assert h.recorder.of(AutonomyReadinessChanged)[-1].readiness.ready


async def test_a_red_check_blocks_the_entries_without_changing_the_state(h: Harness) -> None:
    rig = await make(h)
    rig.facts.broken["reconciliation"] = "the broker was not read"
    await rig.state.tick()
    assert not rig.state.permits_entries() and state_of(rig.state, rig.account) is S.AUTONOMOUS
    overview = await rig.state.overview()
    assert not overview.entries_permitted and "reconciliation" in overview.entries_reason
    rig.facts.broken.clear()
    await rig.state.tick()
    assert rig.state.permits_entries()


async def test_a_failure_to_gather_the_readiness_is_never_read_as_ready(h: Harness) -> None:
    rig = await make(h)
    rig.facts.explode = True
    report = await rig.state.readiness(fresh=True)
    assert not report.ready and not rig.state.permits_entries()


async def test_the_halt_cuts_everything_and_a_person_resumes_it(h: Harness) -> None:
    rig = await make(h)
    await rig.state.tick()
    halted = await rig.state.halt("critical error", actor="supervisor")
    assert halted.state is S.HALTED and halted.halted_reason == "critical error (supervisor)"
    assert rig.state.halted() and not rig.state.permits_entries() and rig.halts == ["critical error"]
    again = await rig.state.halt("a second one")
    assert again.halted_reason == "critical error (supervisor)"  # idempotent: the first reason stays
    assert rig.halts == ["critical error", "a second one"]  # the agents are told again (the link may have been down)
    resumed = await rig.state.resume(rig.account.id, actor="user")
    assert resumed.state is S.AUTONOMOUS and rig.state.permits_entries()
    changes = [(e.previous, e.current) for e in h.recorder.of(AccountStateChanged)]
    assert changes == [(S.AUTONOMOUS, S.HALTED), (S.HALTED, S.AUTONOMOUS)]


async def test_resume_and_halt_name_the_active_account_only(h: Harness) -> None:
    rig = await make(h)
    with pytest.raises(Conflict) as caught:
        await rig.state.resume("someone-else")
    assert caught.value.code == "not_active_account"
    with pytest.raises(Conflict):
        await rig.state.check_halt_target("someone-else")
    await rig.state.check_halt_target(rig.account.id)


# ------------------------------------------------------------------------------------------------------ a real account (ADR 0044 §4)


async def test_a_real_account_is_halted_until_a_person_resumes_it_in_this_process(h: Harness) -> None:
    rig = await make(h, environment=Environment.LIVE)
    await rig.state.tick()
    assert (
        state_of(rig.state, rig.account) is S.HALTED and not rig.state.halted()
    )  # the process is not halted, the account is
    assert not rig.state.permits_entries()
    overview = await rig.state.overview()
    assert overview.real_money and not overview.resumed_in_this_process and overview.state is S.HALTED
    assert overview.state_reason is not None and "real account" in overview.state_reason

    await rig.state.resume(rig.account.id, actor="user")
    assert state_of(rig.state, rig.account) is S.AUTONOMOUS and rig.state.permits_entries()

    restarted = new_service(h, rig.accounts, rig.facts, [])
    await restarted.start()
    await restarted.tick()
    assert (
        restarted.effective(rig.account) is S.HALTED and not restarted.permits_entries()
    )  # a restart forgets the person


# ------------------------------------------------------------------------------------------------------ the store


async def test_a_halt_survives_a_restart_and_nothing_else_is_carried(h: Harness) -> None:
    rig = await make(h)
    await rig.state.halt("critical error")
    restarted = new_service(h, rig.accounts, rig.facts, [])
    await restarted.start()
    assert restarted.halted() and restarted.status.halted_reason == "critical error (system)"
    await restarted.resume(rig.account.id)
    after = new_service(h, rig.accounts, rig.facts, [])
    await after.start()
    assert not after.halted()
    stored = await h.repos.state.get(STATE_KEY)
    assert stored is not None and stored["state"] == "AUTONOMOUS"


async def test_a_halt_stored_by_the_ladder_is_still_read_as_a_halt(h: Harness) -> None:
    rig = await make(h)
    await h.repos.state.set(
        STATE_KEY, {"mode": "HALTED", "since": h.clock.now().isoformat(), "haltedReason": "before K1"}
    )
    restarted = new_service(h, rig.accounts, rig.facts, [])
    await restarted.start()
    assert restarted.halted() and restarted.status.halted_reason == "before K1"
    await h.repos.state.set(STATE_KEY, {"mode": "ARMED", "since": h.clock.now().isoformat()})
    fresh = new_service(h, rig.accounts, rig.facts, [])
    await fresh.start()
    assert not fresh.halted()  # any rung of the old ladder is AUTONOMOUS now


async def test_resuming_that_cannot_be_recorded_is_refused_but_a_halt_is_not(
    h: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = await make(h)

    async def broken(key: str, value: object) -> None:
        raise Unavailable("database unavailable", code="database_unavailable")

    monkeypatch.setattr(h.repos.state, "set", broken)
    assert (await rig.state.halt("db is down")).state is S.HALTED  # a safety action never waits for the database
    with pytest.raises(Unavailable) as caught:
        await rig.state.resume(rig.account.id)
    assert caught.value.code == "store_unavailable" and rig.state.halted()  # not changed
