"""The FastAPI application: ``create_app`` wires the access guard, CORS, the error envelope, the routers, the live stream and the
engine's life cycle onto a container.

* Middleware order matters: **CORS is outermost** (a preflight is answered before it is judged, and a refusal still carries
  the headers a browser needs to *read* it), the access guard inside it.
* The HTTP docs pages are off; the OpenAPI schema is served under ``/api`` — so it is guarded like everything else — and
  generated in-process for the cockpit's types (``app.openapi()``).
* The engine (database, recovery, agent socket, jobs) starts with the application and stops with it. Tests hand in a prepared
  container and ``start_engine=False``: they drive the cycles by hand.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import psycopg
from fastapi import Depends, FastAPI, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from trading_os import __version__
from trading_os.api.capabilities import document_capabilities, enforce_capability
from trading_os.api.errors import document_error_envelope, install_error_handlers
from trading_os.api.routes import (
    account_state,
    accounts,
    autonomy,
    data,
    execution,
    guardian,
    journal,
    market,
    risk,
    strategies,
    strategy,
    system,
    why,
)
from trading_os.api.routes import governance as governance_routes
from trading_os.api.security import AccessGuardMiddleware
from trading_os.api.websocket.snapshot import build_snapshot
from trading_os.api.websocket.stream import CockpitStream
from trading_os.app.config import REPO_ROOT, Settings, get_settings
from trading_os.app.container import Container, build_container
from trading_os.app.worker_container import data_center, job_kinds
from trading_os.governance.service import GovernanceService
from trading_os.infrastructure.storage.artifacts import ArtifactStore
from trading_os.platform.strategies.registry import StrategyRegistry
from trading_os.runtime.engine import Engine
from trading_os.runtime.jobs.queue import JobQueue


def _operation_id(route: APIRoute) -> str:
    """``accounts_connect`` rather than ``connect_api_accounts__account_id__connect_post``: stable, readable generated names — the
    tag first, then the function's name without a word that only repeats the tag (``list_accounts`` → ``accounts_list``)."""
    if not route.tags:
        return route.name
    tag = str(route.tags[0])
    words = [word for word in route.name.split("_") if word.rstrip("s") != tag.rstrip("s")]
    return "_".join([tag, *words])


def create_app(
    settings: Settings | None = None, *, container: Container | None = None, start_engine: bool = True
) -> FastAPI:
    settings = settings or get_settings()
    own_container = container is None
    container = container or build_container(settings)
    schema_url = settings.database_url.get_secret_value() if own_container and settings.database_url else None
    engine = Engine(container, schema_url=schema_url)
    stream = CockpitStream(lambda accounts: build_snapshot(container, accounts), clock=container.clock)
    stream.subscribe(container.events)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if start_engine:
            await engine.start()
        try:
            yield
        finally:
            if start_engine:
                await engine.stop()

    app = FastAPI(
        title="Trading OS core",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
        generate_unique_id_function=_operation_id,
        dependencies=[
            Depends(enforce_capability)
        ],  # ADR 0052: every operation's capability, before the route reads anything
    )
    governance = GovernanceService(container.db)
    app.state.container = container
    app.state.engine = engine
    app.state.stream = stream
    app.state.governance = governance
    app.state.strategies = StrategyRegistry(container.db, ArtifactStore(REPO_ROOT / "var" / "artifacts"))
    app.state.data = data_center(settings, container.db, JobQueue(container.db, job_kinds()))
    install_error_handlers(app)

    @app.exception_handler(psycopg.errors.InsufficientPrivilege)
    async def role_refused(request: Request, error: psycopg.errors.InsufficientPrivilege) -> JSONResponse:
        """A statement the call's database role may not run (an agent's request reaching the kernel's tables): a refusal, not a crash."""
        return JSONResponse(
            {
                "code": "capability_missing",
                "message": "this operation is not open to this principal's database role",
                "details": {},
            },
            status_code=403,
        )

    document_error_envelope(app)
    document_capabilities(app)

    token = settings.trading_os_cockpit_token
    app.add_middleware(
        AccessGuardMiddleware,
        token=token.get_secret_value() if token else None,
        origins=settings.origins,
        resolve_token=governance.resolve_token,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["authorization", "content-type"],
        max_age=600,
    )

    for router in (
        system.router, accounts.router, accounts.active_router, account_state.router, autonomy.router, risk.router, execution.router,
        market.router, journal.router, strategy.router, guardian.router, why.router, governance_routes.router,
        strategies.router, data.router,
    ):  # fmt: skip
        app.include_router(router)

    @app.websocket("/ws")
    async def live(websocket: WebSocket) -> None:
        await stream.serve(websocket)

    return app
