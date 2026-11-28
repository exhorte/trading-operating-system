"""Reading the import graph of ``trading_os`` for the architecture tests (docs/strategy-platform/14 §5).

Every ``import`` and ``from … import`` counts, including the ones inside a function: a lazy import is still a dependency. A node is a
top-level package (``trading_os.services``), except inside the domain, where each context is its own node (``trading_os.domain.risk``),
because the cycles that matter are between contexts.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from functools import cache
from pathlib import Path

import trading_os

PACKAGE_ROOT = Path(trading_os.__file__).parent


def modules() -> Iterator[tuple[str, Path]]:
    for path in sorted(PACKAGE_ROOT.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        relative = path.relative_to(PACKAGE_ROOT.parent).with_suffix("")
        parts = list(relative.parts)
        if parts[-1] == "__init__":
            parts.pop()
        yield ".".join(parts), path


def imported(path: Path, module: str) -> set[str]:
    """The ``trading_os`` modules a file imports (absolute names; relative imports resolved)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    package = module if path.name == "__init__.py" else module.rpartition(".")[0]
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names if a.name.startswith("trading_os"))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")[: len(package.split(".")) - node.level + 1]
                name = ".".join([*base, node.module] if node.module else base)
            else:
                name = node.module or ""
            if name.startswith("trading_os"):
                found.add(name)
    return found


def node_of(module: str) -> str:
    parts = module.split(".")
    if len(parts) >= 3 and parts[1] == "domain":
        return f"trading_os.domain.{parts[2]}"  # events.py and primitives.py are nodes of their own
    return ".".join(parts[:2])


@cache
def edges() -> frozenset[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for module, path in modules():
        source = node_of(module)
        for target in imported(path, module):
            dest = node_of(target)
            if dest != source:
                found.add((source, dest))
    return frozenset(found)


def cyclic_edges() -> set[tuple[str, str]]:
    """The edges inside a strongly connected component of the package graph: the ones that make a cycle."""
    graph: dict[str, set[str]] = {}
    for a, b in edges():
        graph.setdefault(a, set()).add(b)
        graph.setdefault(b, set())
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    component: dict[str, int] = {}
    counter = [0, 0]

    def visit(v: str) -> None:
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on_stack.add(v)
        for w in sorted(graph[v]):
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on_stack:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            while True:
                w = stack.pop()
                on_stack.discard(w)
                component[w] = counter[1]
                if w == v:
                    break
            counter[1] += 1

    for v in sorted(graph):
        if v not in index:
            visit(v)
    return {(a, b) for a, b in edges() if component[a] == component[b]}


def importers_of(prefix: str, *, under: str) -> list[str]:
    """Files under ``trading_os/<under>`` that import a module starting with ``prefix``."""
    offenders = []
    for module, path in modules():
        if not (module == f"trading_os.{under}" or module.startswith(f"trading_os.{under}.")):
            continue
        if any(t == prefix or t.startswith(prefix + ".") for t in imported(path, module)):
            offenders.append(path.relative_to(PACKAGE_ROOT).as_posix())
    return offenders


if __name__ == "__main__":  # print the cyclic edges, to freeze them in test_no_new_cycles.py
    for a, b in sorted(cyclic_edges()):
        print(f'    ("{a}", "{b}"),')
