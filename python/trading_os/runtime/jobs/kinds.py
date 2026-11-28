"""Job kinds: for each, the payload a job carries and the result it returns, both pydantic models, checked at both ends.

A kind is declared by the context that owns the work (the strategy platform declares ``strategy.import``, the research lab
``backtest.run``…), each in its own lot. The queue only knows the kinds it is handed; an unknown kind is refused, never stored.

``AGENT_JOB_KINDS`` is the list of kinds an agent's tools may queue. Migration 0008 holds the same list in its row-level security policy
(``research.job``, policy ``agent_insert``); a test compares the two.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict

from trading_os.shared.errors import ValidationFailed

KIND_NAME = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+(:[a-z0-9_]+)?$")

AGENT_JOB_KINDS: tuple[str, ...] = (
    "strategy.import",
    "strategy.inspect",
    "backtest.run",
    "study.run",
    "robustness.run",
    "report.render",
    "data.import",
)


class UnknownJobKind(ValidationFailed):
    code = "unknown_job_kind"


@dataclass(frozen=True)
class JobKind:
    name: str
    payload: type[BaseModel]
    result: type[BaseModel]
    heavy: bool = False  # not claimed during a quiet window
    max_attempts: int = 3

    def __post_init__(self) -> None:
        if not KIND_NAME.match(self.name):
            raise ValueError(f"not a job kind name: {self.name!r} (family.name, optionally :variant)")
        if self.max_attempts < 1:
            raise ValueError("a job kind allows at least one attempt")


class JobKinds:
    def __init__(self, kinds: Iterable[JobKind] = ()) -> None:
        self._kinds: dict[str, JobKind] = {}
        for kind in kinds:
            self.register(kind)

    def register(self, kind: JobKind) -> None:
        if kind.name in self._kinds:
            raise ValueError(f"job kind {kind.name!r} is declared twice")
        self._kinds[kind.name] = kind

    def get(self, name: str) -> JobKind:
        try:
            return self._kinds[name]
        except KeyError:
            raise UnknownJobKind(f"unknown job kind {name!r}") from None

    def names(self) -> tuple[str, ...]:
        return tuple(self._kinds)


# ----- a kind of its own, for the plumbing: a worker that answers proves the queue, the lease and the role end to end -------------
class NoopPayload(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    note: str = ""


class NoopResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    echo: str


SYSTEM_NOOP = JobKind("system.noop", NoopPayload, NoopResult)


async def noop_handler(context: Any) -> NoopResult:
    payload: NoopPayload = context.payload
    return NoopResult(echo=payload.note)


def default_kinds() -> JobKinds:
    """The kinds every worker knows today. Each lot that adds work registers its kind here (21: D2, D3, E1, E2, F2…)."""
    return JobKinds([SYSTEM_NOOP])
