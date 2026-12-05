"""No new import cycle between packages (lot C5; docs/strategy-platform/14 §5, 20 §6).

The cycles below were there on 2026-11-27 (state of reference, 12 E11). They are listed so that none is **added**: a new edge inside a
cycle fails this test. Removing one is welcome — delete its line here in the same commit (K1 removes the autonomy ones, J1 most of the
rest). A pair ``(a, b)`` reads « a imports b, and b reaches a back ».
"""

from __future__ import annotations

from tests.architecture.imports import cyclic_edges

KNOWN_CYCLIC_EDGES = {
    # composition roots (accepted: app wires everything, api and runtime are wired by it)
    ("trading_os.api", "trading_os.app"),
    ("trading_os.api", "trading_os.services"),
    ("trading_os.app", "trading_os.api"),
    ("trading_os.app", "trading_os.runtime"),
    ("trading_os.app", "trading_os.services"),
    ("trading_os.runtime", "trading_os.app"),
    ("trading_os.runtime", "trading_os.services"),
    ("trading_os.services", "trading_os.runtime"),
    # lazy imports between two entry points
    ("trading_os.cli", "trading_os.mcp"),
    ("trading_os.mcp", "trading_os.cli"),
    # inside the domain: shared identity types (lot J1)
    # the account state (ADR 0044, lot K1): K1 cut its edges to accounts; why-no-trade still reads risk and guardian, and execution
    # still reads the route — the same edges as the ladder's, under the new name
    ("trading_os.domain.account_state", "trading_os.domain.guardian"),
    ("trading_os.domain.account_state", "trading_os.domain.risk"),
    ("trading_os.domain.execution", "trading_os.domain.account_state"),
    ("trading_os.domain.accounts", "trading_os.domain.providers"),
    ("trading_os.domain.accounts", "trading_os.domain.risk"),
    ("trading_os.domain.execution", "trading_os.domain.accounts"),
    ("trading_os.domain.execution", "trading_os.domain.positions"),
    ("trading_os.domain.execution", "trading_os.domain.risk"),
    ("trading_os.domain.guardian", "trading_os.domain.positions"),
    ("trading_os.domain.positions", "trading_os.domain.execution"),
    ("trading_os.domain.providers", "trading_os.domain.accounts"),
    ("trading_os.domain.risk", "trading_os.domain.positions"),
    ("trading_os.domain.risk", "trading_os.domain.providers"),
}


def test_no_import_cycle_is_added() -> None:
    added = sorted(cyclic_edges() - KNOWN_CYCLIC_EDGES)
    assert not added, f"new import cycle(s): {added} — depend on a port, or move the shared type down a layer"


def test_the_list_of_known_cycles_shrinks_when_one_is_broken() -> None:
    gone = sorted(KNOWN_CYCLIC_EDGES - cyclic_edges())
    assert not gone, f"these cycles are broken — well done — remove them from KNOWN_CYCLIC_EDGES: {gone}"
