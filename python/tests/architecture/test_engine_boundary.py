"""ADR 0050 §3: NautilusTrader is imported only at the engine boundary and in the strategy SDK.

Everything else in ``trading_os`` — the risk engine, execution, accounts, providers, services, API — stays engine-free, so an engine
change (or a removal) touches one package. The risk gate itself is engine-free too: it is the Trading OS risk engine, not Nautilus'.
"""

from __future__ import annotations

import ast
from pathlib import Path

import trading_os

PACKAGE_ROOT = Path(trading_os.__file__).parent
ALLOWED = ("platform/engine/", "platform/sdk/")
ENGINE_FREE_EVEN_INSIDE_THE_BOUNDARY = (
    "platform/engine/risk_gate.py",
    "platform/engine/manifest.py",
    "platform/engine/__init__.py",
    # the registry and the inspector read manifests and parameter models without the engine (15 §2.2, §2.3)
    "platform/sdk/__init__.py",
    "platform/sdk/manifest.py",
    "platform/sdk/params.py",
)


def nautilus_importers() -> list[str]:
    found: list[str] = []
    for path in sorted(PACKAGE_ROOT.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else []
            )
            if any(n == "nautilus_trader" or n.startswith("nautilus_trader.") for n in names):
                found.append(path.relative_to(PACKAGE_ROOT).as_posix())
                break
    return found


def test_only_the_engine_boundary_and_the_sdk_import_nautilus() -> None:
    offenders = [p for p in nautilus_importers() if not p.startswith(ALLOWED)]
    assert not offenders, offenders


def test_the_risk_gate_and_the_manifests_are_engine_free() -> None:
    importers = set(nautilus_importers())
    assert not importers & set(ENGINE_FREE_EVEN_INSIDE_THE_BOUNDARY)


def test_reading_a_manifest_or_a_parameter_model_does_not_load_the_engine() -> None:
    import subprocess
    import sys

    code = (
        "import sys; import trading_os.platform.sdk.manifest, trading_os.platform.sdk.params, trading_os.platform.sdk; "
        "print(any(m == 'nautilus_trader' or m.startswith('nautilus_trader.') for m in sys.modules))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False", out.stderr


def test_the_domain_never_imports_the_platform() -> None:
    offenders = []
    for path in sorted((PACKAGE_ROOT / "domain").rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        if "trading_os.platform" in text:
            offenders.append(path.relative_to(PACKAGE_ROOT).as_posix())
    assert not offenders, offenders
