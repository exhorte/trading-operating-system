"""Migration 0008, part 1 (lot C5, ADR 0051) against a real PostgreSQL: the job queue, the dataset status history, the experiment
conclusions, the ``optuna`` schema, the narrowed version statuses, and the core's audit journals made append-only by the database.

Like ``test_research_schema.py``, the owning role is the connection itself and ``as_role`` switches to a privilege role for what must
be refused. Each test gets its own clone of the migrated template.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from psycopg import errors

from tests.db.test_research_schema import ROLES, add_status, as_role, count, seed
from tests.support.postgres import Server, unique_name
from trading_os.infrastructure.database.migrate import migrate
from trading_os.runtime.jobs.kinds import AGENT_JOB_KINDS

pytestmark = pytest.mark.db

MIGRATION = (
    Path(__file__).resolve().parents[2] / "trading_os/infrastructure/database/migrations/0008_platform_foundation.sql"
)


@pytest.fixture
def conn(fresh_database_url: str) -> Iterator[psycopg.Connection]:
    with psycopg.connect(fresh_database_url, autocommit=True) as c:
        seed(c)
        yield c


def add_job(
    c: psycopg.Connection,
    job_id: str,
    *,
    kind: str = "backtest.run",
    key: str | None = None,
    principal: tuple[str, str] = ("human", "exhorte"),
    priority: int = 50,
) -> None:
    c.execute(
        "INSERT INTO research.job (job_id, kind, payload, priority, idempotency_key, principal_kind, principal_id)"
        " VALUES (%s, %s, '{}', %s, %s, %s, %s)",
        (job_id, kind, priority, key or job_id, *principal),
    )


# ----- additive ---------------------------------------------------------------------------------------------------------------------
async def test_0008_adds_and_changes_no_existing_column(pg_server: Server) -> None:
    name = unique_name()
    url = pg_server.create_database(name)
    snapshot = (
        "SELECT table_schema, table_name, column_name, data_type, is_nullable FROM information_schema.columns"
        " WHERE table_schema IN ('public', 'research') ORDER BY 1, 2, 3"
    )
    try:
        await migrate(url, target="0007")
        with psycopg.connect(url, autocommit=True) as c:
            before = c.execute(snapshot).fetchall()
        assert await migrate(url, target="0008") == ["0008"]
        with psycopg.connect(url, autocommit=True) as c:
            after = c.execute(snapshot).fetchall()
            new_tables = {f"{r[0]}.{r[1]}" for r in after} - {f"{r[0]}.{r[1]}" for r in before}
            assert new_tables == {"research.job", "research.dataset_status", "research.experiment_conclusion"}
            assert [r for r in after if f"{r[0]}.{r[1]}" not in new_tables] == before  # nothing existing was touched
            assert c.execute("SELECT to_regnamespace('optuna') IS NOT NULL").fetchone() == (True,)
    finally:
        pg_server.drop_database(name)


def test_every_research_table_says_what_both_roles_may_read(conn: psycopg.Connection) -> None:
    """0007 has no ALTER DEFAULT PRIVILEGES: a table added without its grants would be silently out of reach (risk R28)."""
    missing = conn.execute(
        "SELECT r, format('%%I.%%I', schemaname, tablename) FROM unnest(%s::text[]) r, pg_tables"
        " WHERE schemaname = 'research' AND NOT has_table_privilege(r, format('%%I.%%I', schemaname, tablename), 'SELECT')",
        (list(ROLES),),
    ).fetchall()
    assert missing == []


# ----- the job queue ----------------------------------------------------------------------------------------------------------------
def test_a_job_is_unique_per_kind_and_key_and_a_lease_always_names_its_worker(conn: psycopg.Connection) -> None:
    add_job(conn, "job_1", key="same")
    with pytest.raises(errors.UniqueViolation):
        add_job(conn, "job_2", key="same")
    add_job(conn, "job_3", key="same", kind="strategy.inspect")  # another kind, another job
    with pytest.raises(errors.CheckViolation):
        conn.execute("UPDATE research.job SET status = 'leased' WHERE job_id = 'job_1'")  # a lease without a worker
    with pytest.raises(errors.CheckViolation):
        conn.execute("UPDATE research.job SET status = 'succeeded' WHERE job_id = 'job_1'")  # finished, but when?
    with pytest.raises(errors.CheckViolation):
        add_job(conn, "job_4", kind="Backtest Run")


def test_a_job_is_never_deleted(conn: psycopg.Connection) -> None:
    add_job(conn, "job_1")
    with pytest.raises(errors.RestrictViolation):
        conn.execute("DELETE FROM research.job")
    with pytest.raises(errors.RestrictViolation):
        conn.execute("TRUNCATE research.job")


def test_research_workers_lease_and_finish_jobs(conn: psycopg.Connection) -> None:
    add_job(conn, "job_1")
    with as_role(conn, "tradingos_research"):
        conn.execute(
            "UPDATE research.job SET status = 'leased', lease_owner = 'worker:1', lease_until = now() + interval '1 minute',"
            " attempts = attempts + 1 WHERE job_id = 'job_1'"
        )
        conn.execute(
            "UPDATE research.job SET status = 'succeeded', lease_owner = NULL, lease_until = NULL, result = '{}',"
            " finished_at = now() WHERE job_id = 'job_1'"
        )
        add_job(conn, "job_child", principal=("system", "worker:1"))  # a study queues its trials
        with pytest.raises(errors.InsufficientPrivilege):  # but never on a human's behalf
            add_job(conn, "job_forged", principal=("human", "exhorte"))
        with pytest.raises(errors.InsufficientPrivilege):  # and a job's identity is not theirs to edit
            conn.execute("UPDATE research.job SET kind = 'report.render' WHERE job_id = 'job_1'")
    assert conn.execute("SELECT status FROM research.job WHERE job_id = 'job_1'").fetchone() == ("succeeded",)


def test_an_agent_sees_and_queues_only_its_own_jobs_of_the_kinds_open_to_agents(conn: psycopg.Connection) -> None:
    add_job(conn, "job_human")
    with as_role(conn, "tradingos_agent"):
        conn.execute("SELECT set_config('tradingos.principal_id', 'agent:a1', false)")
        add_job(conn, "job_a1", principal=("agent", "agent:a1"), priority=150)
        assert count(conn, "SELECT count(*) FROM research.job") == 1  # its own only: not the human's
        refused: list[dict[str, object]] = [
            {"principal": ("agent", "agent:a2"), "priority": 150},  # another agent's name
            {"principal": ("agent", "agent:a1"), "priority": 100},  # ahead of a human's work
            {"principal": ("agent", "agent:a1"), "priority": 150, "kind": "data.import:mt5"},  # MT5 is the core's
            {"principal": ("human", "exhorte"), "priority": 150},
        ]
        for number, attempt in enumerate(refused):
            with pytest.raises(errors.InsufficientPrivilege):
                add_job(conn, f"job_refused_{number}", **attempt)  # type: ignore[arg-type]
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute("UPDATE research.job SET status = 'cancelled', finished_at = now() WHERE job_id = 'job_a1'")
        conn.execute("SELECT set_config('tradingos.principal_id', 'agent:a2', false)")
        assert count(conn, "SELECT count(*) FROM research.job") == 0


def test_the_kinds_open_to_agents_are_the_same_in_the_code_and_in_the_database() -> None:
    policy = re.search(r"AND kind IN \(([^)]*)\)", MIGRATION.read_text(encoding="utf-8"))
    assert policy is not None
    in_sql = {k.strip().strip("'") for k in policy.group(1).split(",")}
    assert in_sql == set(AGENT_JOB_KINDS)


# ----- statuses, datasets, conclusions --------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("role", "status", "kind", "allowed"),
    [
        ("tradingos_agent", "DRAFT", "agent", True),
        ("tradingos_agent", "INSPECTED", "agent", False),
        ("tradingos_agent", "BACKTESTED", "agent", False),
        ("tradingos_agent", "VALIDATED", "agent", False),
        ("tradingos_research", "INSPECTED", "system", True),
        ("tradingos_research", "BACKTESTED", "system", True),
        ("tradingos_research", "VALIDATED", "system", False),
        ("tradingos_research", "APPROVED", "system", False),
    ],
)
def test_a_status_above_draft_is_a_claim_of_evidence_only_its_owner_records(
    conn: psycopg.Connection, role: str, status: str, kind: str, allowed: bool
) -> None:
    with as_role(conn, role):
        if allowed:
            add_status(conn, "v1", status, kind)
        else:
            with pytest.raises(errors.InsufficientPrivilege):
                add_status(conn, "v1", status, kind)


def test_dataset_status_and_conclusions_are_history(conn: psycopg.Connection) -> None:
    conn.execute(
        "INSERT INTO research.dataset_status (dataset_id, status, actor_kind, actor, reason)"
        " VALUES ('d1', 'ARCHIVED', 'human', 'exhorte', 'superseded by a longer import')"
    )
    conn.execute(
        "INSERT INTO research.experiment_conclusion (experiment_id, verdict, text, actor_kind, actor)"
        " VALUES ('e1', 'inconclusive', 'too few trades on VALIDATION', 'human', 'exhorte')"
    )
    for table in ("dataset_status", "experiment_conclusion"):
        with pytest.raises(errors.RestrictViolation):
            conn.execute(f"DELETE FROM research.{table}")
        with pytest.raises(errors.RestrictViolation):
            conn.execute(f"UPDATE research.{table} SET actor = 'someone else'")
    with as_role(conn, "tradingos_research"), pytest.raises(errors.InsufficientPrivilege):
        conn.execute(
            "INSERT INTO research.dataset_status (dataset_id, status, actor_kind, actor, reason)"
            " VALUES ('d1', 'ACTIVE', 'system', 'w', 'brought back')"
        )


def test_an_agents_conclusion_is_always_a_proposal(conn: psycopg.Connection) -> None:
    with as_role(conn, "tradingos_agent"):
        conn.execute(
            "INSERT INTO research.experiment_conclusion (experiment_id, verdict, text, actor_kind, actor, is_proposal)"
            " VALUES ('e1', 'supported', 'stable across windows', 'agent', 'agent:a1', true)"
        )
        with pytest.raises((errors.CheckViolation, errors.InsufficientPrivilege)):
            conn.execute(
                "INSERT INTO research.experiment_conclusion (experiment_id, verdict, text, actor_kind, actor, is_proposal)"
                " VALUES ('e1', 'supported', 'final word', 'agent', 'agent:a1', false)"
            )
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute(
                "INSERT INTO research.experiment_conclusion (experiment_id, verdict, text, actor_kind, actor, is_proposal)"
                " VALUES ('e1', 'supported', 'in a human voice', 'human', 'exhorte', true)"
            )


def test_optuna_has_its_schema_for_the_workers_only(conn: psycopg.Connection) -> None:
    assert count(conn, "SELECT has_schema_privilege('tradingos_research', 'optuna', 'CREATE')::int") == 1
    assert count(conn, "SELECT has_schema_privilege('tradingos_agent', 'optuna', 'USAGE')::int") == 0


# ----- the core's audit journals ------------------------------------------------------------------------------------------------
def test_an_event_of_the_audit_trail_is_never_updated_nor_deleted_even_by_the_owner(conn: psycopg.Connection) -> None:
    conn.execute(
        "INSERT INTO events (event_id, type, occurred_at, payload) VALUES ('evt_1', 'system.heartbeat', now(), '{}')"
    )
    with pytest.raises(errors.RestrictViolation):
        conn.execute("UPDATE events SET type = 'something.else' WHERE event_id = 'evt_1'")
    with pytest.raises(errors.RestrictViolation):
        conn.execute("DELETE FROM events WHERE event_id = 'evt_1'")
    conn.execute("TRUNCATE events")  # the owner's (and the test fixture's) way to empty a database: kept
    assert count(conn, "SELECT count(*) FROM events") == 0


def test_the_transitions_of_execution_commands_are_guarded_the_same_way(conn: psycopg.Connection) -> None:
    rows = conn.execute(
        "SELECT tgname FROM pg_trigger WHERE tgrelid = 'public.command_transitions'::regclass AND NOT tgisinternal"
    ).fetchall()
    assert ("command_transitions_append_only",) in rows
