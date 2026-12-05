"""The account's state — ``AUTONOMOUS`` or ``HALTED`` — and the readiness that gates the entries (ADR 0044, lot K1).

The pure rules live in ``domain/account_state``; this service owns the *one* state of the process (that of the active account; a state
per account comes with the deployments, G3) and what surrounds it:

* **At start, a demo account is AUTONOMOUS** — it resumes by itself, as the pilot of ADR 0043 did. A HALT survives a restart: a core
  that restarts after a critical error stays halted until a person resumes it.
* **A real-money account is HALTED in this process until a person resumes it here**, with the passphrase (ADR 0044 §4). That fact is
  kept in memory only: a restart forgets it, so a real account never trades again after a restart without a person.
* **Entries need more than AUTONOMOUS**: the sixteen readiness checks must be green, *now*. Before the first evaluation, none is
  permitted (fail closed). A red check blocks the entries; it does not change the state.
* **HALT cuts everything**: the state, the entries (the Risk Engine reads ``halted``), and the execution agent's kill switch. It takes
  effect at once in memory and is persisted best-effort — a safety action never waits for the database. **Resuming** is written before
  it is true: if the store is down, it is refused.

Nothing here sends an order.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta

from trading_os.domain.account_state import state as machine
from trading_os.domain.account_state.overview import AccountStateOverview
from trading_os.domain.account_state.readiness import Fact, ReadinessFacts, ReadinessReport, evaluate_readiness
from trading_os.domain.account_state.state import AccountState, AccountStateStatus
from trading_os.domain.accounts.models import Account, Environment
from trading_os.domain.events import AccountStateChanged, AutonomyReadinessChanged
from trading_os.infrastructure.database.repositories import Repositories
from trading_os.services.accounts import AccountService
from trading_os.shared.errors import Conflict, NotFound, Unavailable
from trading_os.shared.events.dispatcher import EventDispatcher
from trading_os.shared.time import Clock

logger = logging.getLogger(__name__)

STATE_KEY = "autonomy"  # the key an older core wrote its ladder under: a stored HALT is read across the change
READINESS_TTL = timedelta(seconds=2)
LIVE_NOT_RESUMED = "real account: halted until a person resumes it in this process, with the passphrase (ADR 0044 §4)"

ReadinessProvider = Callable[[], Awaitable[ReadinessFacts]]
HaltAgents = Callable[[str], Awaitable[int]]


class AccountStateService:
    def __init__(
        self,
        *,
        repos: Repositories,
        events: EventDispatcher,
        clock: Clock,
        accounts: AccountService,
        readiness: ReadinessProvider | None = None,
        halt_agents: HaltAgents | None = None,
    ) -> None:
        self._repos = repos
        self._events = events
        self._clock = clock
        self._accounts = accounts
        self._facts = readiness
        self._halt_agents = halt_agents
        self._status = machine.initial_status(clock.now())
        self._report: ReadinessReport | None = None
        self._resumed_live: set[str] = set()  # real accounts a person resumed in this process
        self._active_blocked = False  # the active account is a real one not resumed here (refreshed on every tick)
        self._lock = asyncio.Lock()

    def wire(self, *, readiness: ReadinessProvider, halt_agents: HaltAgents) -> None:
        """The readiness facts come from services built after this one; the container connects them here."""
        self._facts = readiness
        self._halt_agents = halt_agents

    # ------------------------------------------------------------------------------------------ reading
    @property
    def status(self) -> AccountStateStatus:
        return self._status

    @property
    def state(self) -> AccountState:
        return self._status.state

    def halted(self) -> bool:
        """The emergency stop of the process (the Risk Engine, the execution and the supervisor read it)."""
        return self._status.halted

    def effective(self, account: Account | None) -> AccountState:
        """What this account is really in: HALTED when the process is, and a real account until a person resumed it here."""
        if self._status.halted or account is None:
            return AccountState.HALTED if self._status.halted else AccountState.AUTONOMOUS
        if account.environment is Environment.LIVE and account.id not in self._resumed_live:
            return AccountState.HALTED
        return AccountState.AUTONOMOUS

    def effective_reason(self, account: Account | None) -> str | None:
        if self._status.halted:
            return self._status.halted_reason or "emergency stop"
        if self.effective(account) is AccountState.HALTED:
            return LIVE_NOT_RESUMED
        return None

    def permits_entries(self) -> bool:
        """New entries may go on: AUTONOMOUS, the active account not a real one waiting for a person, and readiness green now."""
        return not self._status.halted and not self._active_blocked and self._report is not None and self._report.ready

    async def overview(self) -> AccountStateOverview:
        account = await self._active_quietly()
        await self._refresh_active(account)
        effective = self.effective(account)
        return AccountStateOverview(
            status=self._status, state=effective, state_reason=self.effective_reason(account),
            active_account_id=self._accounts.active_account_id,
            real_money=account is not None and account.environment is Environment.LIVE,
            resumed_in_this_process=account is not None and account.id in self._resumed_live,
            entries_permitted=self.permits_entries(), entries_reason=self._entries_reason(account), readiness=self._report,
        )  # fmt: skip

    def _entries_reason(self, account: Account | None) -> str:
        if (reason := self.effective_reason(account)) is not None:
            return f"HALTED: {reason}"
        if self._report is None:
            return "the readiness checks have not been evaluated yet"
        if not self._report.ready:
            return f"{len(self._report.blockers)} readiness check(s) red: {', '.join(self._report.blockers)}"
        return "AUTONOMOUS: every readiness check is green"

    # ------------------------------------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        """AUTONOMOUS, unless a halt was stored — it stays until a person resumes it. A real account waits for a person anyway."""
        now = self._clock.now()
        self._status = machine.initial_status(now)
        self._resumed_live.clear()
        previous: AccountStateStatus | None = None
        try:
            previous = machine.from_stored(await self._repos.state.get(STATE_KEY))
        except Unavailable:
            logger.warning(
                "account state: the stored state could not be read, starting AUTONOMOUS (entries wait for readiness)"
            )
        except ValueError:
            logger.warning(
                "account state: the stored state is unreadable, starting AUTONOMOUS (entries wait for readiness)"
            )
        if previous is not None and previous.halted:
            self._status = previous
            logger.warning("account state: still HALTED from before the restart (%s)", previous.halted_reason)
        await self._refresh_active(await self._active_quietly())
        await self._persist(self._status, required=False)

    # ------------------------------------------------------------------------------------------ readiness
    async def readiness(self, *, fresh: bool = False) -> ReadinessReport:
        now = self._clock.now()
        if not fresh and self._report is not None and now - self._report.evaluated_at < READINESS_TTL:
            return self._report
        try:
            facts = await self._facts() if self._facts is not None else ReadinessFacts()
        except Exception as error:  # fail closed on any bug or outage while gathering — never « ready » by accident
            logger.exception("account state: the readiness facts could not be gathered")
            facts = ReadinessFacts(
                python_core=Fact(ok=False, detail=f"readiness could not be gathered: {type(error).__name__}")
            )
        report = evaluate_readiness(facts, now)
        previous = self._report
        self._report = report
        if previous is None or (previous.ready, previous.blockers) != (report.ready, report.blockers):
            await self._events.publish(
                AutonomyReadinessChanged(account_id=self._accounts.active_account_id, readiness=report)
            )
        return report

    # ------------------------------------------------------------------------------------------ gestures
    async def halt(self, reason: str, *, actor: str = "system") -> AccountStateStatus:
        """Cut everything: the state, the entries, the execution agent's kill switch. Idempotent — and the agents are told again even
        if the state was already HALTED (the first attempt may have found the link down)."""
        async with self._lock:
            new = machine.halt(self._status, reason=f"{reason} ({actor})", now=self._clock.now())
            status = await self._transition(new, required=False)
        if self._halt_agents is not None:
            try:
                told = await self._halt_agents(reason)
                logger.warning("account state: HALT (%s, by %s) — %d execution agent(s) told", reason, actor, told)
            except Exception:  # the halt itself stands; a missing agent is reported by the supervisor, not hidden here
                logger.exception("account state: HALT could not reach the execution agents")
        return status

    async def resume(self, account_id: str, *, actor: str = "user") -> AccountStateStatus:
        """A person resumes the active account: the halt is lifted, and a real account may trade in this process. Written before it is
        true. The entries still wait for a green readiness."""
        async with self._lock:
            if account_id != self._accounts.active_account_id:
                raise Conflict(
                    f"{account_id!r} is not the active account: one state per process until the deployments (G3)",
                    code="not_active_account",
                )
            account = await self._accounts.effective(account_id)
            new = machine.resume(self._status, reason=f"resumed by {actor}", now=self._clock.now())
            status = await self._transition(new, required=True)
            if account.environment is Environment.LIVE and account.id not in self._resumed_live:
                self._resumed_live.add(account.id)
                logger.warning(
                    "account state: the real account %s was resumed by %s in this process", account.id, actor
                )
                await self._events.publish(
                    AccountStateChanged(
                        account_id=account.id, previous=AccountState.HALTED, current=AccountState.AUTONOMOUS,
                        reason=f"real account resumed by {actor}",
                    )
                )  # fmt: skip
            await self._refresh_active(account)
            return status

    async def check_halt_target(self, account_id: str) -> None:
        """``halt`` stops the whole process; through ``/accounts/{id}/halt`` it must name the active account."""
        if account_id != self._accounts.active_account_id:
            raise Conflict(
                f"{account_id!r} is not the active account: one state per process until the deployments (G3)",
                code="not_active_account",
            )

    # ------------------------------------------------------------------------------------------ the periodic duty
    async def tick(self) -> None:
        """Every couple of seconds: the readiness, and whether the active account is a real one waiting for a person."""
        await self._refresh_active(await self._active_quietly())
        if self._facts is not None:
            await self.readiness(fresh=True)

    # ------------------------------------------------------------------------------------------ internals
    async def _active_quietly(self) -> Account | None:
        active = self._accounts.active_account_id
        if active is None:
            return None
        try:
            return await self._accounts.effective(active)
        except (NotFound, Unavailable):
            return None

    async def _refresh_active(self, account: Account | None) -> None:
        self._active_blocked = (
            account is not None and account.environment is Environment.LIVE and account.id not in self._resumed_live
        )

    async def _transition(self, new: AccountStateStatus, *, required: bool) -> AccountStateStatus:
        """``required``: persist first and refuse if that fails (resuming must be on record); otherwise apply at once and persist
        best-effort (a safety action never waits for the database)."""
        old = self._status
        if new is old:
            return old
        if required:
            await self._persist(new, required=True)
            self._status = new
        else:
            self._status = new
            await self._persist(new, required=False)
        await self._events.publish(
            AccountStateChanged(
                account_id=self._accounts.active_account_id, previous=old.state, current=new.state,
                reason=new.last_transition.reason if new.last_transition else "",
            )
        )  # fmt: skip
        return new

    async def _persist(self, status: AccountStateStatus, *, required: bool) -> None:
        try:
            await self._repos.state.set(STATE_KEY, status.model_dump(mode="json"))
        except Unavailable as error:
            if required:
                raise Unavailable(
                    "the account state could not be recorded, so it was not changed", code="store_unavailable"
                ) from error
            logger.error("account state: the new state could not be persisted (%s)", error.safe_message)
