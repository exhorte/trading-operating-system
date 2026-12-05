"""« Démarrer le système » (ADR 0034): the vocabulary of the start-up sequence and of the verdict « may the system take a position? ».

Three things are kept apart on purpose:

* **A — the application** (core, database, cockpit) is up: it authorises no order;
* **B — the trading system** is started: engines verified, the account attached, the broker reconciled;
* **C — the entries** are permitted: the account is AUTONOMOUS (ADR 0044) and every condition of § 2.2 holds *now*.

This module is models only: the service that gathers the facts is ``services/startup.py``.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import Field

from trading_os.domain.account_state.state import AccountState
from trading_os.domain.accounts.models import Environment
from trading_os.domain.primitives import DomainModel

REAL_ACCOUNT_BANNER = "COMPTE RÉEL — LES ORDRES PEUVENT ENTRAÎNER UNE PERTE FINANCIÈRE"


class StartupStageState(StrEnum):
    STOPPED = "STOPPED"  # not running (and not meant to be, in this mode or without an account)
    STARTING = "STARTING"  # the start-up sequence is on it, or it has not completed its first cycle
    READY = "READY"  # verified and available, not in use
    RUNNING = "RUNNING"  # verified and working
    DEGRADED = "DEGRADED"  # works, impaired: stale data, a job running late, a silent agent
    FAILED = "FAILED"  # does not work
    HALTED = "HALTED"  # the system is halted: new entries are cut


class StartupStage(DomainModel):
    stage_id: str
    order: int
    label: str
    state: StartupStageState
    detail: str
    blocking: bool = False  # a red here stops the start-up sequence itself (no database, no account, no terminal)


class EntryCheck(DomainModel):
    """One condition that must hold before the system takes a position (mission § 2.2)."""

    check_id: str
    label: str
    ok: bool
    detail: str
    source: Literal["readiness", "startup"]


class StartupRunState(StrEnum):
    RUNNING = "RUNNING"
    DONE = "DONE"  # verified, attached, reconciled, every condition green
    PARTIAL = "PARTIAL"  # started, but a condition of § 2.2 is red: the entries wait for it (see ``message``)
    BLOCKED = "BLOCKED"  # could not start: no database, no account, no terminal, or the system is HALTED


class StartupRun(DomainModel):
    run_id: str
    state: StartupRunState
    started_at: datetime
    finished_at: datetime | None = None
    current_stage: str | None = None
    account_state: AccountState | None = None  # the account's state when the run finished
    message: str = ""
    blocked_on: list[str] = Field(default_factory=list)  # stage ids or check ids that stopped it


class AccountPanel(DomainModel):
    """The configuration screen's facts about the selected account — never a secret (the terminal keeps the password, ADR 0013)."""

    account_id: str
    name: str
    provider: str
    server: str
    account_type: str
    environment: Environment
    currency: str
    login_masked: str
    connected: bool
    status: str
    status_detail: str | None = None
    balance: float | None = None
    equity: float | None = None
    leverage: int | None = None
    terminal_trade_allowed: bool | None = None
    trading_enabled: bool  # the user's « Enable / Disable Trading » switch
    agent_connected: bool = False
    agent_tradable: bool | None = None


class StartupStatus(DomainModel):
    evaluated_at: datetime
    run: StartupRun | None = None
    stages: list[StartupStage]
    checks: list[EntryCheck]
    checks_green: bool  # every condition of § 2.2 holds
    blockers: list[str]  # the ids of the checks that do not
    state: AccountState  # AUTONOMOUS or HALTED (ADR 0044)
    halted: bool
    halted_reason: str | None = None
    entries_authorized: bool  # the system may take a position right now: AUTONOMOUS, and every check green
    entries_reason: str  # why, in one line
    real_account: bool
    real_account_banner: str | None = None
    account: AccountPanel | None = None
    can_start: bool
    can_resume: bool = False  # HALTED, and a person may lift it (POST /api/accounts/{id}/resume, with the passphrase)
