"""The financial kernel never depends on the platform, and the platform never reaches the broker (ADR 0051 §2, 0053;
docs/strategy-platform/14 §5). Lazy imports count.
"""

from __future__ import annotations

import pytest

from tests.architecture.imports import importers_of

# The one module of the platform that will call the kernel's services: the hosts' bridge (lot G2). Nothing else, ever.
PLATFORM_MAY_CALL_THE_KERNEL = ("platform/hosting/bridge.py",)


@pytest.mark.parametrize("kernel", ["domain", "services"])
def test_the_kernel_never_imports_the_platform(kernel: str) -> None:
    assert importers_of("trading_os.platform", under=kernel) == []


@pytest.mark.parametrize("broker_side", ["trading_os.infrastructure.mt5", "trading_os.services.senders"])
def test_no_module_of_the_platform_reaches_the_broker(broker_side: str) -> None:
    assert importers_of(broker_side, under="platform") == []


def test_the_platform_calls_the_kernels_services_only_through_the_hosts_bridge() -> None:
    offenders = [
        p for p in importers_of("trading_os.services", under="platform") if p not in PLATFORM_MAY_CALL_THE_KERNEL
    ]
    assert offenders == []


def test_shared_depends_on_nothing_else_of_trading_os() -> None:
    for other in (
        "domain",
        "services",
        "infrastructure",
        "platform",
        "runtime",
        "app",
        "api",
        "governance",
        "cli",
        "launcher",
    ):
        assert importers_of(f"trading_os.{other}", under="shared") == [], other


def test_the_job_queue_knows_nothing_of_the_business() -> None:
    """``runtime/jobs`` is plumbing: a context declares its kind and its handler, the queue never imports them."""
    for business in ("trading_os.domain", "trading_os.services", "trading_os.platform", "trading_os.api"):
        assert importers_of(business, under="runtime.jobs") == [], business
