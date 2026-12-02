"""13 A10 (lot G4): a read worker never starts MetaTrader; a terminal it started anyway is closed and the attach fails (R16, R27).

A fake process table and a fake package stand in for Windows and MetaTrader5: ``initialize`` of the fake can be told to "start" a
terminal as a child of the worker, exactly what the real package did on 2026-11-25.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import Any

import pytest

from trading_os.infrastructure.mt5.protocol import dispatch
from trading_os.infrastructure.mt5.terminal_manager import (
    GuardedTerminal,
    ProcessEntry,
    TerminalManager,
    TerminalNotRunningError,
    TerminalOrphanedError,
)

WORKER = 5000
INSTALL = r"C:\Program Files\MetaTrader 5 EXNESS"
EXE = INSTALL + r"\terminal64.exe"


@dataclass
class FakeTable:
    processes: list[ProcessEntry] = field(default_factory=list)
    terminated: list[int] = field(default_factory=list)

    def snapshot(self) -> list[ProcessEntry]:
        return list(self.processes)

    def terminate(self, pid: int) -> bool:
        self.terminated.append(pid)
        self.processes = [p for p in self.processes if p.pid != pid]
        return True


def base_table(*, terminal_parent: int | None = 1200, executable: str | None = EXE) -> FakeTable:
    table = FakeTable(
        [
            ProcessEntry(4, 0, "System", None),
            ProcessEntry(1200, 4, "explorer.exe", None),
            ProcessEntry(4000, 1200, "python.exe", None),  # the core
            ProcessEntry(WORKER, 4000, "python.exe", None),  # this worker
        ]
    )
    if terminal_parent is not None:
        table.processes.append(ProcessEntry(7000, terminal_parent, "terminal64.exe", executable))
    return table


class FakePackage:
    """What the worker calls. ``spawn`` = the terminal the real ``initialize`` would start (parent: this worker)."""

    def __init__(self, table: FakeTable, *, spawn: ProcessEntry | None = None) -> None:
        self.table = table
        self.spawn = spawn
        self.calls: list[str] = []

    def initialize(self, *args: Any, **kwargs: Any) -> bool:
        self.calls.append("initialize")
        if self.spawn is not None:
            self.table.processes.append(self.spawn)
        return True

    def shutdown(self) -> None:
        self.calls.append("shutdown")

    def account_info(self) -> dict[str, Any]:
        return {"login": 1}


def guarded(table: FakeTable, package: FakePackage) -> GuardedTerminal:
    return GuardedTerminal(package, TerminalManager(table, own_pid=WORKER))


def test_without_a_running_terminal_initialize_is_refused_and_nothing_is_started() -> None:
    table = base_table(terminal_parent=None)
    package = FakePackage(table, spawn=ProcessEntry(7100, WORKER, "terminal64.exe", EXE))
    with pytest.raises(TerminalNotRunningError):
        guarded(table, package).initialize(path=EXE)
    assert package.calls == []  # the package was never asked: it would have started MetaTrader without its agent
    assert all(p.name != "terminal64.exe" for p in table.processes)


def test_a_terminal_running_elsewhere_does_not_count_for_this_path() -> None:
    table = base_table(executable=r"C:\Program Files\MetaTrader 5 FTMO\terminal64.exe")
    package = FakePackage(table)
    with pytest.raises(TerminalNotRunningError):
        guarded(table, package).initialize(path=EXE)
    with pytest.raises(TerminalNotRunningError):
        guarded(table, package).initialize(path=INSTALL)  # the folder form of the account's terminal_path
    assert package.calls == []


@pytest.mark.parametrize("path", [EXE, INSTALL, INSTALL + "\\", None])
def test_with_the_terminal_open_initialize_runs_as_before(path: str | None) -> None:
    table = base_table()
    package = FakePackage(table)
    kwargs = {"path": path} if path else {}
    assert guarded(table, package).initialize(timeout=60000, **kwargs) is True
    assert package.calls == ["initialize"]
    assert table.terminated == []


def test_a_terminal_whose_path_cannot_be_read_is_not_refused_before_the_call() -> None:
    table = base_table(executable=None)
    package = FakePackage(table)
    assert guarded(table, package).initialize(path=EXE) is True


@pytest.mark.parametrize("parent", [WORKER, 5100])  # a child of the worker, or of a helper the worker started
def test_a_terminal_started_by_the_call_is_closed_and_the_call_fails(parent: int) -> None:
    table = base_table(executable=None)  # an unreadable path let the call through: the after-check catches what it did
    if parent != WORKER:
        table.processes.append(ProcessEntry(parent, WORKER, "helper.exe", None))
    spawned = ProcessEntry(7100, parent, "terminal64.exe", EXE)
    package = FakePackage(table, spawn=spawned)
    with pytest.raises(TerminalOrphanedError) as caught:
        guarded(table, package).initialize(path=EXE)
    assert table.terminated == [7100]
    assert [p.pid for p in caught.value.closed] == [7100]
    assert package.calls == ["initialize", "shutdown"]
    assert 7000 not in table.terminated  # the person's own terminal is never touched


def test_the_codes_cross_the_pipe_to_the_core() -> None:
    table = base_table(terminal_parent=None)
    answer = dispatch(guarded(table, FakePackage(table)), {"id": 1, "fn": "initialize", "kwargs": {"path": EXE}})
    assert answer["ok"] is False and answer["code"] == "terminal_not_running"

    table = base_table(executable=None)
    package = FakePackage(table, spawn=ProcessEntry(7100, WORKER, "terminal64.exe", EXE))
    answer = dispatch(guarded(table, package), {"id": 2, "fn": "initialize", "kwargs": {"path": EXE}})
    assert answer["code"] == "terminal_orphaned"


def test_other_calls_go_straight_to_the_package() -> None:
    table = base_table()
    answer = dispatch(guarded(table, FakePackage(table)), {"id": 3, "fn": "account_info"})
    assert answer["ok"] is True


@pytest.mark.skipif(sys.platform != "win32", reason="the Toolhelp process table is Windows-only")
def test_the_windows_process_table_sees_this_process_and_its_parent() -> None:
    from trading_os.infrastructure.mt5.terminal_manager import WindowsProcessTable

    entries = {p.pid: p for p in WindowsProcessTable().snapshot()}
    me = entries[os.getpid()]
    assert me.parent_pid == os.getppid()
    assert me.name.lower().startswith("python")
