"""Who owns ``terminal64.exe`` (13 A10, risks R16 and R27).

MetaTrader is started by a person (or by the launcher's ``mt5 start``, with its agent attached) — never by a read worker. The package's
``initialize()`` starts a terminal itself when none is running, and that terminal comes up **without** the execution agent: on
2026-11-25 the core's worker relaunched MetaTrader after a restart and the account was seen without its agent (R16 confirmed).

The rule, applied inside the read worker around every ``initialize``:

1. **before**: a terminal must already be running (the one at ``path`` when a path is given); otherwise the call is refused with
   ``terminal_not_running`` and nothing is started;
2. **after**: no ``terminal64.exe`` may have this worker as an ancestor; one that does was started by the call — it is closed at once and
   the call fails with ``terminal_orphaned`` (an incident for the core).

The launcher's position probe goes through the same worker, so the same rule covers it (R27).

``WindowsProcessTable`` reads the process table with the Toolhelp API (``ctypes``, no dependency, a few milliseconds); the rule itself
only sees the ``ProcessTable`` protocol, so it is tested with a fake table.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import PureWindowsPath
from typing import Any, Protocol

TERMINAL_EXE = "terminal64.exe"


@dataclass(frozen=True)
class ProcessEntry:
    pid: int
    parent_pid: int
    name: str
    executable: str | None  # None when the process cannot be opened to read its image path


class ProcessTable(Protocol):
    def snapshot(self) -> list[ProcessEntry]: ...

    def terminate(self, pid: int) -> bool: ...


class TerminalNotRunningError(Exception):
    code = "terminal_not_running"


class TerminalOrphanedError(Exception):
    code = "terminal_orphaned"

    def __init__(self, message: str, closed: Iterable[ProcessEntry]) -> None:
        super().__init__(message)
        self.closed = tuple(closed)


def _same_terminal(entry: ProcessEntry, path: str) -> bool:
    """``path`` is the terminal's executable or its installation folder (the account's ``terminal_path``)."""
    if entry.executable is None:
        return True  # cannot be read: not refused here — the after-check is the safety net if a call starts another one
    wanted = PureWindowsPath(path)
    exe = PureWindowsPath(entry.executable)
    if wanted.suffix.lower() == ".exe":
        return str(exe).lower() == str(wanted).lower()
    return str(exe.parent).lower().rstrip("\\") == str(wanted).lower().rstrip("\\")


class TerminalManager:
    def __init__(self, table: ProcessTable, *, own_pid: int | None = None) -> None:
        self._table = table
        self._own_pid = own_pid if own_pid is not None else os.getpid()

    def terminals(self, path: str | None = None) -> list[ProcessEntry]:
        found = [p for p in self._table.snapshot() if p.name.lower() == TERMINAL_EXE]
        return [p for p in found if path is None or _same_terminal(p, path)]

    def require_running(self, path: str | None = None) -> ProcessEntry:
        running = self.terminals(path)
        if not running:
            where = f" at {path}" if path else ""
            raise TerminalNotRunningError(
                f"no MetaTrader terminal is running{where}: a read worker never starts one (open MetaTrader with its agent first)"
            )
        return running[0]

    def descendants_terminals(self, ancestor_pid: int | None = None) -> list[ProcessEntry]:
        """Terminals whose chain of parents reaches ``ancestor_pid`` (this worker by default)."""
        root = self._own_pid if ancestor_pid is None else ancestor_pid
        table = self._table.snapshot()
        parent_of = {p.pid: p.parent_pid for p in table}
        orphans = []
        for entry in table:
            if entry.name.lower() != TERMINAL_EXE:
                continue
            seen: set[int] = set()
            pid = entry.parent_pid
            while pid and pid not in seen:
                if pid == root:
                    orphans.append(entry)
                    break
                seen.add(pid)
                pid = parent_of.get(pid, 0)
        return orphans

    def close_own_terminals(self) -> list[ProcessEntry]:
        """Close every terminal this process started (directly or through a child). Returns those it found."""
        found = self.descendants_terminals()
        for entry in found:
            self._table.terminate(entry.pid)
        return found


class GuardedTerminal:
    """The MetaTrader5 package, with A10 around ``initialize``. Every other attribute is the package's own."""

    def __init__(self, module: Any, manager: TerminalManager) -> None:
        self._module = module
        self._manager = manager

    def __getattr__(self, name: str) -> Any:
        return getattr(self._module, name)

    def initialize(self, *args: Any, **kwargs: Any) -> Any:
        path = kwargs.get("path") or (args[0] if args and isinstance(args[0], str) else None)
        self._manager.require_running(path)
        try:
            return self._module.initialize(*args, **kwargs)
        finally:
            closed = self._manager.close_own_terminals()
            if closed:
                self._module.shutdown()
                pids = ", ".join(str(p.pid) for p in closed)
                raise TerminalOrphanedError(
                    f"initialize started a MetaTrader terminal (pid {pids}) without its agent: it was closed", closed
                )


# ----- the real process table (Windows) -----------------------------------------------------------------------------------
class WindowsProcessTable:
    """Toolhelp32 snapshot + ``QueryFullProcessImageNameW``. Read-only, except ``terminate`` (used on orphans only)."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise OSError("the Windows process table is only available on Windows")
        import ctypes
        from ctypes import wintypes

        self._ctypes = ctypes
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * 260),
            ]

        self._entry_type = PROCESSENTRY32W
        k = self._kernel32
        k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k.OpenProcess.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        k.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k.CloseHandle.argtypes = [wintypes.HANDLE]

    def _image(self, pid: int) -> str | None:
        ctypes, k = self._ctypes, self._kernel32
        handle = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        try:
            size = ctypes.c_ulong(32768)
            buffer = ctypes.create_unicode_buffer(size.value)
            if not k.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return None
            return str(buffer.value)
        finally:
            k.CloseHandle(handle)

    def snapshot(self) -> list[ProcessEntry]:
        ctypes, k = self._ctypes, self._kernel32
        snap = k.CreateToolhelp32Snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
        if snap in (None, ctypes.c_void_p(-1).value):
            raise OSError(ctypes.get_last_error(), "CreateToolhelp32Snapshot failed")
        entries: list[ProcessEntry] = []
        try:
            entry = self._entry_type()
            entry.dwSize = ctypes.sizeof(self._entry_type)
            more = k.Process32FirstW(snap, ctypes.byref(entry))
            while more:
                name = str(entry.szExeFile)
                pid = int(entry.th32ProcessID)
                image = self._image(pid) if name.lower() == TERMINAL_EXE else None
                entries.append(ProcessEntry(pid, int(entry.th32ParentProcessID), name, image))
                more = k.Process32NextW(snap, ctypes.byref(entry))
        finally:
            k.CloseHandle(snap)
        return entries

    def terminate(self, pid: int) -> bool:
        k = self._kernel32
        handle = k.OpenProcess(0x0001, False, pid)  # PROCESS_TERMINATE
        if not handle:
            return False
        try:
            return bool(k.TerminateProcess(handle, 1))
        finally:
            k.CloseHandle(handle)


def guard_terminal(module: Any, table_factory: Callable[[], ProcessTable] = WindowsProcessTable) -> GuardedTerminal:
    return GuardedTerminal(module, TerminalManager(table_factory()))
