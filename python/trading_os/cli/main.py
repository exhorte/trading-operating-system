"""``python -m trading_os`` — the command line of the core.

    serve                       run the core: API, WebSocket, engine (loopback only) — it never migrates (ADR 0051)
    worker                      a research worker: claims jobs from research.job, at a lowered priority
    governance set-passphrase   the owner's passphrase for the strengthened gestures (typed in a terminal, never shown)
    db migrate | status | manual    the database schema (migrate needs --backup, or --no-backup "<reason>")
    import-candles FILE         load candles (JSON Lines) into the database
    export-history              export candles from the running MT5 terminal (read-only)
    list-symbols                the broker symbols behind canonical names (read-only)
    spread-history              the spread per New York window from the broker's tick history (read-only)
    validate                   the validation bench: one strategy, one frozen configuration, one past period (ADR 0026)
    launcher plan | status      look at the machine and plan a start-up (read-only, ADR 0038)
    mcp                         the read-only MCP server (needs the ``mcp`` extra)
    strategies register-builtin the strategies of python/strategies as registry versions (same code = same version)
    gen-types                   generate the cockpit's TypeScript types from the core's own schemas

Nothing here places an order, arms the autonomy or changes a rule: those are gestures a person makes in the cockpit.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from trading_os.domain.primitives import Timeframe
from trading_os.launcher.cli import register as register_launcher
from trading_os.shared.errors import TradingOsError, ValidationFailed

if TYPE_CHECKING:
    import uvicorn

LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})


def run[T](coroutine: Awaitable[T]) -> T:
    """Run ``coroutine`` on a Selector loop: psycopg's async mode cannot run on Windows' default Proactor loop, and nothing in the core
    needs a Proactor-only feature (the MT5 worker is driven through threads)."""

    async def wrapper() -> T:
        return await coroutine

    return asyncio.run(wrapper(), loop_factory=asyncio.SelectorEventLoop)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading_os", description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")

    serve = commands.add_parser("serve", help="run the core (loopback only)")
    serve.add_argument("--host", help="default: API_HOST (127.0.0.1). Only a loopback address is accepted")
    serve.add_argument("--port", type=int, help="default: API_PORT (8000)")
    serve.set_defaults(handler=_serve)

    worker = commands.add_parser(
        "worker", help="run a research worker: claims jobs from research.job, at a lowered priority (ADR 0051)"
    )
    worker.add_argument("--once", action="store_true", help="run at most one job, then exit (smoke check)")
    worker.add_argument("--max-parallel", type=int, help="default: RESEARCH_MAX_PARALLEL, else the cores minus two")
    worker.set_defaults(handler=_worker)

    governance = commands.add_parser("governance", help="the owner's passphrase (ADR 0052)").add_subparsers(
        dest="governance_command", required=True
    )
    governance.add_parser(
        "set-passphrase",
        help="set (or change, with the current one) the passphrase of the strengthened gesture — typed, never shown",
    ).set_defaults(handler=_set_passphrase)
    governance.add_parser("status", help="whether a passphrase is set").set_defaults(handler=_governance_status)
    issue = governance.add_parser(
        "issue-token",
        help="issue a capability token to an agent or a service, after the passphrase — shown once, here only",
    )
    issue.add_argument("--name", required=True, help="the principal becomes agent:<name> (or service:<name>)")
    issue.add_argument("--kind", choices=["agent", "service"], default="agent")
    issue.add_argument("--capabilities", required=True, help="comma-separated, e.g. read:platform,research:run")
    issue.add_argument("--days", type=int, default=30, help="lifetime, 1 to 90 days")
    issue.set_defaults(handler=_issue_token)

    db = commands.add_parser("db", help="the database schema").add_subparsers(dest="db_command", required=True)
    migrate = db.add_parser(
        "migrate", help="apply the pending migrations — after a backup (the launcher takes it and passes --backup)"
    )
    migrate.add_argument("--target", help="stop after this version, e.g. 0002")
    safety = migrate.add_mutually_exclusive_group()
    safety.add_argument(
        "--backup", type=Path, help="the pg_dump -Fc archive taken just before (checked, never trusted)"
    )
    safety.add_argument(
        "--no-backup",
        dest="no_backup",
        metavar="REASON",
        help="migrate without a backup: a written reason (throwaway database)",
    )
    migrate.set_defaults(handler=_db_migrate)
    db.add_parser("status", help="which migrations are applied, pending or drifted").set_defaults(handler=_db_status)
    manual = db.add_parser("manual", help="run ONE destructive script from migrations/manual (a human decision)")
    manual.add_argument("name")
    manual.add_argument("--confirm", required=True, help="repeat the script's name to confirm")
    manual.set_defaults(handler=_db_manual)

    imp = commands.add_parser("import-candles", help="load candles (JSON Lines) into the database")
    imp.add_argument("file", type=Path)
    imp.set_defaults(handler=_import_candles)

    export = commands.add_parser("export-history", help="export candles from the running MT5 terminal as JSON Lines")
    export.add_argument("--symbol", required=True, help="the broker's name, e.g. XAUUSDm")
    export.add_argument("--timeframe", default="M15", choices=[t.value for t in Timeframe])
    export.add_argument("--bars", type=int, default=26_000, help="the last N bars (ignored with --from/--to)")
    export.add_argument("--from", dest="start", help="inclusive UTC bound, e.g. 2024-06-01T00:00:00Z")
    export.add_argument("--to", dest="end", help="EXCLUSIVE UTC bound, e.g. 2025-06-06T13:30:00Z")
    export.add_argument("--out", type=Path, default=Path("candles.jsonl"))
    export.set_defaults(handler=_export_history)

    symbols = commands.add_parser("list-symbols", help="the broker symbols behind canonical names (read-only)")
    symbols.add_argument("--canonical", nargs="+", default=["EURUSD", "GBPUSD", "XAUUSD"])
    symbols.set_defaults(handler=_list_symbols)

    spreads = commands.add_parser(
        "spread-history", help="the spread per New York window from the tick history (read-only)"
    )
    spreads.add_argument("--symbols", nargs="+", default=["EURUSDm", "XAUUSDm"], help="broker names")
    spreads.add_argument("--start", required=True, help="UTC date YYYY-MM-DD, inclusive")
    spreads.add_argument("--end", required=True, help="UTC date YYYY-MM-DD, exclusive")
    spreads.add_argument("--server-offset", type=float, default=0.0, help="server clock minus UTC, hours (Exness: 0)")
    spreads.set_defaults(handler=_spread_history)

    check = commands.add_parser(
        "validate", help="measure one strategy, as written, on a past period — it never searches (ADR 0026)"
    )
    check.add_argument("--strategy", choices=["S01", "S02"], required=True)
    check.add_argument("--symbol", required=True, help="broker name, e.g. EURUSDm")
    check.add_argument("--from", dest="start", required=True, help="UTC date or time, inclusive")
    check.add_argument("--to", dest="end", required=True, help="UTC date or time, exclusive")
    check.add_argument(
        "--spread", type=float, required=True, help="price units, constant (the history of the day is not available)"
    )
    check.add_argument("--commission", type=float, default=0.0, help="round trip, price units")
    check.add_argument("--slippage", type=float, default=0.0, help="price units against a stop that is hit")
    check.add_argument(
        "--risk-percent", type=float, default=1.0, help="percent of the capital risked per trade, for the Monte Carlo"
    )
    check.add_argument("--cost-threshold", type=float, default=0.25)
    check.add_argument("--digits", type=int, default=5, help="price decimals of the symbol")
    check.add_argument("--out-dir", type=Path, default=Path("exports/validation"))
    check.set_defaults(handler=_validate)

    strategies = commands.add_parser("strategies", help="the strategy registry (lot D1)").add_subparsers(
        dest="strategies_command", required=True
    )
    builtin = strategies.add_parser(
        "register-builtin", help="register python/strategies/* as versions (same code = same version)"
    )
    builtin.add_argument(
        "names", nargs="*", help="folder names; default: every strategy (the template only when named)"
    )
    builtin.set_defaults(handler=_register_builtin)

    commands.add_parser("mcp", help="the read-only MCP server on stdio").set_defaults(handler=_mcp)

    register_launcher(commands)

    types = commands.add_parser("gen-types", help="generate the cockpit's TypeScript types (lib/api/generated.ts)")
    types.add_argument("--out", type=Path, help="default: lib/api/generated.ts at the repository root")
    types.add_argument("--check", action="store_true", help="write nothing; exit 1 when the file on disk is stale")
    types.set_defaults(handler=_gen_types)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    # A console (or a pipe) that cannot encode an arrow or a dash must not turn a report into a crash.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    handler: Callable[[argparse.Namespace], int] = args.handler
    try:
        return handler(args)
    except TradingOsError as error:
        print(f"error: {error.safe_message}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


# ------------------------------------------------------------------------------------------------------ handlers


def _database_url() -> str:
    from trading_os.app.config import get_settings

    url = get_settings().database_url
    if url is None:
        raise ValidationFailed(
            "DATABASE_URL is not configured (scripts/start.ps1 writes it to .env)", code="database_not_configured"
        )
    return url.get_secret_value()


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    from trading_os.app.config import get_settings
    from trading_os.app.main import create_app
    from trading_os.shared.logging.setup import setup_logging

    settings = get_settings()
    host = args.host or settings.api_host
    port = args.port or settings.api_port
    if host not in LOOPBACK:
        raise ValidationFailed(
            f"{host!r} is not a loopback address: the core listens on this machine only", code="not_loopback"
        )
    if settings.database_url is None:
        raise ValidationFailed(
            "DATABASE_URL is not configured (scripts/start.ps1 writes it to .env)", code="database_not_configured"
        )
    setup_logging(settings.log_level)
    if settings.trading_os_cockpit_token is None:
        print(
            "warning: TRADINGOS_COCKPIT_TOKEN is not set — every request but /api/system/health will be refused",
            file=sys.stderr,
        )
    run(uvicorn.Server(server_config(create_app(settings), host, port, settings.log_level)).serve())
    return 0


def server_config(app: Any, host: str, port: int, level: str) -> uvicorn.Config:
    """The uvicorn configuration of the core. Two settings are deliberate, both about the WebSocket's credential, which travels in
    the query string (a browser cannot set a header on a WebSocket):

    * ``access_log=False`` — the access line prints the URL;
    * ``log_config=None`` — uvicorn's own logging set-up would replace the masked handler ``setup_logging`` installed, and its
      handshake line (``"WebSocket /ws?access_token=…" [accepted]``) is not an access line: it is written at INFO, whatever
      ``access_log`` says."""
    import uvicorn

    return uvicorn.Config(
        app, host=host, port=port, log_level=level.lower(), access_log=False, log_config=None, loop="none"
    )


def _worker(args: argparse.Namespace) -> int:
    from trading_os.app.config import get_settings
    from trading_os.app.worker_container import build_worker
    from trading_os.runtime.process import lower_own_priority
    from trading_os.shared.logging.setup import setup_logging

    settings = get_settings()
    if args.max_parallel is not None:
        settings = settings.model_copy(update={"research_max_parallel": args.max_parallel})
    setup_logging(settings.log_level)
    lowered = lower_own_priority()
    process = build_worker(settings)

    async def go() -> int:
        await process.db.open()
        try:
            if args.once:
                ran = await process.worker.run_once()
                print("ran one job" if ran else "no job to run")
                return 0
            stop = asyncio.Event()
            print(
                f"worker {process.worker.worker_id} running (priority {'lowered' if lowered else 'unchanged'}); Ctrl+C stops it"
            )
            try:
                await process.worker.run(stop)
            except asyncio.CancelledError:
                stop.set()
            return 0
        finally:
            await process.db.close()

    return run(go())


def _with_governance[T](work: Callable[[Any], Awaitable[T]]) -> T:
    from trading_os.governance.service import GovernanceService
    from trading_os.infrastructure.database.pool import Database

    async def go() -> T:
        db = Database(_database_url(), min_size=1, max_size=1)
        await db.open()
        try:
            return await work(GovernanceService(db))
        finally:
            await db.close()

    return run(go())


def _set_passphrase(args: argparse.Namespace) -> int:
    """A human in a terminal (19 §4.3): the first passphrase, or a new one after the current one. Claude Code never runs this."""
    import getpass

    is_set, _ = _with_governance(lambda g: g.passphrase_status())
    current = getpass.getpass("current passphrase: ") if is_set else None
    new = getpass.getpass("new passphrase (12 characters at least): ")
    if getpass.getpass("the same again: ") != new:
        raise ValidationFailed("the two passphrases differ: nothing changed", code="passphrase_mismatch")
    if current is None:
        _with_governance(lambda g: g.set_first_passphrase(new))
    else:
        _with_governance(lambda g: g.change_passphrase(current, new))
    print("passphrase set: the cockpit's strengthened gestures can be made")
    return 0


def _issue_token(args: argparse.Namespace) -> int:
    """A secret never goes out through the API: a token is issued here, in a terminal, after the passphrase, and printed once."""
    import getpass
    import hashlib
    from datetime import timedelta

    from trading_os.governance.principals import OWNER

    capabilities = [c.strip() for c in args.capabilities.split(",") if c.strip()]
    act = f"{args.kind}:{args.name} {','.join(sorted(capabilities))} {args.days}d"
    digest = hashlib.sha256(act.encode("utf-8")).hexdigest()
    passphrase = getpass.getpass("passphrase: ")

    async def work(governance: Any) -> Any:
        proof = await governance.create_gesture(
            OWNER, op="CLI governance issue-token", target=act, payload_sha256=digest, passphrase=passphrase
        )
        await governance.consume_gesture(
            proof.gesture_id, OWNER, op="CLI governance issue-token", target=act, payload_sha256=digest
        )
        return await governance.issue_token(
            name=args.name,
            kind=args.kind,
            capabilities=capabilities,
            lifetime=timedelta(days=args.days),
            issued_by=OWNER,
            gesture_id=proof.gesture_id,
        )

    issued = _with_governance(work)
    print(f"{issued.principal_id} — {', '.join(issued.capabilities)} — until {issued.expires_at:%Y-%m-%d %H:%M} UTC")
    print(f"grant {issued.token_id}; the token (shown once, keep it in the agent's own secret store):")
    print(issued.token)
    return 0


def _governance_status(args: argparse.Namespace) -> int:
    is_set, updated = _with_governance(lambda g: g.passphrase_status())
    print(f"passphrase: set ({updated:%Y-%m-%d %H:%M} UTC)" if is_set and updated else "passphrase: not set")
    return 0


def _db_migrate(args: argparse.Namespace) -> int:
    """Nothing pending is applied without a backup checked here, or a written reason (ADR 0051 §7)."""
    from trading_os.infrastructure.database.backup import BackupRefused, check_no_backup_reason, verify_dump
    from trading_os.infrastructure.database.migrate import migrate, status

    url = _database_url()
    pending = [r for r in run(status(url)) if not r.applied and (args.target is None or r.version <= args.target)]
    if pending:
        if args.backup is not None:
            checked = verify_dump(args.backup)
            print(
                f"backup checked: {checked.path.name} ({checked.size_bytes} bytes, {checked.modified_at:%Y-%m-%d %H:%M} UTC)"
            )
        elif args.no_backup is not None:
            reason = check_no_backup_reason(args.no_backup)
            print(f"warning: migrating WITHOUT a backup — reason given: {reason}", file=sys.stderr)
        else:
            names = ", ".join(f"{r.version}_{r.name}" for r in pending)
            raise BackupRefused(
                f"{len(pending)} migration(s) pending ({names}) and no backup given: pass --backup <pg_dump -Fc archive> "
                '(TradingOS.bat takes it for you) or --no-backup "<reason>" for a throwaway database'
            )
    applied = run(migrate(url, target=args.target))
    print(f"applied: {', '.join(applied)}" if applied else "nothing to apply: the schema is up to date")
    return 0


def _db_status(args: argparse.Namespace) -> int:
    from trading_os.infrastructure.database.migrate import status

    rows = run(status(_database_url()))
    for row in rows:
        state = "DRIFTED" if row.drifted else ("applied" if row.applied else "pending")
        print(f"{row.version}_{row.name:<24} {state}")
    return 1 if any(r.drifted for r in rows) else 0


def _db_manual(args: argparse.Namespace) -> int:
    from trading_os.infrastructure.database.migrate import run_manual

    if args.confirm != args.name:
        raise ValidationFailed(
            "--confirm must repeat the script's name: this changes data and is not undone", code="not_confirmed"
        )
    run(run_manual(_database_url(), args.name))
    print(f"ran manual script {args.name}")
    return 0


def _with_repositories[T](work: Callable[[Any], Awaitable[T]]) -> T:
    from trading_os.infrastructure.database.pool import Database
    from trading_os.infrastructure.database.repositories import Repositories

    async def go() -> T:
        db = Database(_database_url())
        await db.open()
        try:
            return await work(Repositories.create(db))
        finally:
            await db.close()

    return run(go())


def _import_candles(args: argparse.Namespace) -> int:
    from trading_os.cli.candles import import_candles

    async def work(repos: Any) -> int:
        total = await import_candles(repos, args.file)
        row = await repos.market._db.fetch_one(
            "SELECT count(*) AS n, min(open_time) AS oldest, max(open_time) AS newest FROM candles"
        )
        print(f"upserted {total} candles; the table now holds {row['n']} rows, {row['oldest']} → {row['newest']}")
        return total

    _with_repositories(work)
    return 0


def _validate(args: argparse.Namespace) -> int:
    from trading_os.cli.history import parse_utc
    from trading_os.cli.validate import build_settings, validate
    from trading_os.domain.validation.simulate import TradeCosts
    from trading_os.shared.time import SystemClock

    settings, variant = build_settings(
        strategy_id=args.strategy, symbol=args.symbol, start=parse_utc(args.start), end=parse_utc(args.end),
        costs=TradeCosts(spread=args.spread, commission=args.commission, stop_slippage=args.slippage),
        risk_percent=args.risk_percent, cost_threshold=args.cost_threshold, digits=args.digits,
    )  # fmt: skip

    async def work(repos: Any) -> int:
        report, paths = await validate(
            repos, settings=settings, variant=variant, out_dir=args.out_dir, now=SystemClock().now()
        )  # fmt: skip
        print(
            f"{report.metrics.trades} trade(s) on {report.evaluated_candles} evaluated candle(s) — configuration {report.fingerprint}"
        )
        for warning in report.warnings:
            print(f"! {warning}")
        for path in paths:
            print(f"wrote {path}")
        return report.metrics.trades

    _with_repositories(work)
    return 0


def _export_history(args: argparse.Namespace) -> int:
    from trading_os.cli.history import export_history, parse_utc
    from trading_os.cli.terminal import open_terminal

    async def go() -> None:
        async with open_terminal() as terminal:
            result = await export_history(
                terminal, symbol=args.symbol, timeframe=Timeframe(args.timeframe), out=args.out, bars=args.bars,
                start=parse_utc(args.start) if args.start else None, end=parse_utc(args.end) if args.end else None,
            )  # fmt: skip
        note = "" if result.offset_known else " (the broker clock could not be measured — read as UTC)"
        print(
            f"wrote {result.written} candles to {args.out} ({args.symbol} {args.timeframe}, {result.oldest} → {result.newest}){note}"
        )

    run(go())
    return 0


def _list_symbols(args: argparse.Namespace) -> int:
    from trading_os.cli.history import list_symbols
    from trading_os.cli.terminal import open_terminal

    async def go() -> None:
        async with open_terminal() as terminal:
            for line in await list_symbols(terminal, args.canonical):
                print(line)

    run(go())
    return 0


def _spread_history(args: argparse.Namespace) -> int:
    from trading_os.cli.history import parse_utc
    from trading_os.cli.spreads import render, report_symbol
    from trading_os.cli.terminal import open_terminal

    async def go() -> None:
        async with open_terminal() as terminal:
            summary = await terminal.account_summary()
            print(
                f"READ-ONLY. account trade_mode={summary['trade_mode']} server={summary['server']} currency={summary['currency']}"
            )
            for name in args.symbols:
                await terminal.select(name)
                report = await report_symbol(
                    terminal, name, parse_utc(args.start), parse_utc(args.end), args.server_offset
                )
                if report is None:
                    candidates = [row.get("name") for row in await terminal.symbols_like(name)]
                    print(f"warning: {name!r} is not a broker symbol; candidates: {candidates or 'none'}")
                    continue
                print("\n".join(render(report)))

    run(go())
    return 0


def _register_builtin(args: argparse.Namespace) -> int:
    from trading_os.app.config import REPO_ROOT
    from trading_os.cli.strategies import register_builtin, render

    done = run(
        register_builtin(
            _database_url(),
            strategies_root=REPO_ROOT / "python" / "strategies",
            artifacts_root=REPO_ROOT / "var" / "artifacts",
            names=args.names,
        )
    )
    print("\n".join(render(done)))
    return 0


def _mcp(args: argparse.Namespace) -> int:
    from trading_os.mcp.server import main as run_server

    return run_server()


def _gen_types(args: argparse.Namespace) -> int:
    from trading_os.devtools import gen

    out: Path = args.out or gen.DEFAULT_OUT
    if args.check:
        stale = gen.is_stale(out)
        print(f"{out}: {'STALE — run `python -m trading_os gen-types`' if stale else 'up to date'}")
        return 1 if stale else 0
    print(f"wrote {gen.write(out)} lines to {out}")
    return 0
