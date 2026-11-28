"""Migration 0007 — the `research` schema and its two privilege roles (ADR 0047, 0048, 0049) against a real PostgreSQL.

These tests are the proof that the financial boundary is technical: an agent's role cannot approve a version, grant an authorization,
start a DEMO or LIVE deployment, read or queue a run on the locked FINAL_TEST partition, nor touch a single table outside `research`.
The owning role (the core, the human gesture) is the connection itself; ``as_role`` switches to a privilege role for the statements that
must be refused. Every test gets its own database cloned from the migrated template: append-only history cannot be cleaned up, by design.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
import pytest
from psycopg import errors

from tests.support.postgres import Server, unique_name
from trading_os.infrastructure.database.migrate import migrate

pytestmark = pytest.mark.db

SHA = "a" * 64
OTHER_SHA = "b" * 64
ROLES = ("tradingos_research", "tradingos_agent")
SECRETISH = re.compile(r"password|passwd|secret|token|api_?key|credential|private_?key", re.IGNORECASE)
ACCOUNT = "12345678"


# ----- seed (written by the owning role) -----------------------------------------------------------------------------------------
def add_version(
    c: psycopg.Connection, version_id: str, *, strategy: str = "s01", no: int = 1, kind: str = "human"
) -> None:
    c.execute(
        "INSERT INTO research.strategy_version (version_id, strategy_id, version_no, author_kind, author, code_sha256,"
        " dependencies_sha256, param_schema, manifest, artifact_path) VALUES (%s, %s, %s, %s, 'tester', %s, %s, '{}', '{}', %s)",
        (version_id, strategy, no, kind, SHA, SHA, f"strategies/{strategy}/{version_id}"),
    )


def add_config(c: psycopg.Connection, config_id: str, version_id: str) -> None:
    c.execute(
        "INSERT INTO research.strategy_config (config_id, version_id, params, config_sha256, author_kind, author)"
        " VALUES (%s, %s, '{}', %s, 'human', 'tester')",
        (config_id, version_id, hashlib.sha256(config_id.encode()).hexdigest()),
    )


def add_status(c: psycopg.Connection, version_id: str, status: str, kind: str = "human") -> None:
    c.execute(
        "INSERT INTO research.strategy_version_status (version_id, status, actor_kind, actor) VALUES (%s, %s, %s, 'tester')",
        (version_id, status, kind),
    )


def add_dataset(c: psycopg.Connection, dataset_id: str, *, partitions: bool = True) -> None:
    c.execute(
        "INSERT INTO research.dataset (dataset_id, name, symbol, kind, source, row_count, content_sha256, catalog_path, synthetic)"
        " VALUES (%s, 'synthetic gold', 'XAUUSDm', 'quotes', 'synthetic', 1000, %s, %s, true)",
        (dataset_id, SHA, f"catalog/{dataset_id}"),
    )
    if partitions:
        for part, start, end in (
            ("TRAIN", "2026-01-01", "2026-06-01"),
            ("VALIDATION", "2026-06-01", "2026-09-01"),
            ("FINAL_TEST", "2026-09-01", "2026-11-01"),
        ):
            c.execute(
                "INSERT INTO research.dataset_partition (dataset_id, partition, start_ts, end_ts) VALUES (%s, %s, %s, %s)",
                (dataset_id, part, start, end),
            )


def add_run(
    c: psycopg.Connection, run_id: str, partition: str = "TRAIN", *, by: str = "human", study: str | None = None
) -> None:
    c.execute(
        "INSERT INTO research.backtest_run (run_id, study_id, version_id, config_id, dataset_id, partition, requested_by_kind,"
        " requested_by) VALUES (%s, %s, 'v1', 'c1', 'd1', %s, %s, 'tester')",
        (run_id, study, partition, by),
    )


def add_access(c: psycopg.Connection, run_id: str) -> None:
    c.execute(
        "INSERT INTO research.final_test_access (dataset_id, version_id, config_id, run_id, actor_kind, actor, reason)"
        " VALUES ('d1', 'v1', 'c1', %s, 'human', 'tester', 'one look at the end of the work')",
        (run_id,),
    )


def add_deployment(
    c: psycopg.Connection, dep_id: str, env: str, *, version: str = "v1", config: str = "c1", kind: str = "system"
) -> None:
    account = ACCOUNT if env in ("DEMO", "LIVE") else None
    c.execute(
        "INSERT INTO research.deployment (deployment_id, version_id, config_id, environment, account_id, created_by_kind, created_by)"
        " VALUES (%s, %s, %s, %s, %s, %s, 'tester')",
        (dep_id, version, config, env, account, kind),
    )


def add_authorization(
    c: psycopg.Connection,
    auth_id: str,
    dep_id: str,
    level: str,
    *,
    granted: str = "now()",
    expires: str = "now() + interval '1 day'",
) -> None:
    c.execute(
        f"INSERT INTO research.deployment_authorization (authorization_id, deployment_id, level, granted_by, granted_at, expires_at)"
        f" VALUES (%s, %s, %s, 'exhorte', {granted}, {expires})",
        (auth_id, dep_id, level),
    )


def seed(c: psycopg.Connection) -> None:
    c.execute(
        "INSERT INTO research.strategy (strategy_id, name, author, origin_kind, framework, license_status)"
        " VALUES ('s01', 'S01', 'exhorte', 'builtin', 'tradingos', 'declared_by_user')"
    )
    add_version(c, "v1")
    add_config(c, "c1", "v1")
    add_status(c, "v1", "DRAFT")
    add_status(c, "v1", "INSPECTED", "system")
    add_status(c, "v1", "APPROVED")
    add_dataset(c, "d1")
    c.execute(
        "INSERT INTO research.experiment (experiment_id, kind, title, hypothesis, protocol, planned_trials, author_kind, author)"
        " VALUES ('e1', 'optimization', 'a title', 'a hypothesis written first', '{}', 20, 'human', 'tester')"
    )
    c.execute(
        "INSERT INTO research.optimization_study (study_id, experiment_id, version_id, dataset_id, partition, sampler, directions,"
        " optuna_study_name) VALUES ('st1', 'e1', 'v1', 'd1', 'TRAIN', 'tpe', '[\"maximize\"]', 'st1')"
    )
    add_run(c, "r_train")
    add_access(c, "r_final")
    add_run(c, "r_final", "FINAL_TEST")
    add_deployment(c, "dp_paper", "PAPER")
    add_deployment(c, "dp_demo", "DEMO")
    add_authorization(c, "au1", "dp_demo", "DEMO")
    c.execute(
        "INSERT INTO research.deployment_event (deployment_id, kind, actor_kind, actor) VALUES ('dp_demo', 'created', 'system', 'runtime')"
    )


@pytest.fixture
def conn(fresh_database_url: str) -> Iterator[psycopg.Connection]:
    with psycopg.connect(fresh_database_url, autocommit=True) as c:
        seed(c)
        yield c


@contextmanager
def as_role(c: psycopg.Connection, role: str) -> Iterator[None]:
    c.execute(f"SET ROLE {role}")
    try:
        yield
    finally:
        c.execute("RESET ROLE")


def count(c: psycopg.Connection, query: str) -> int:
    row = c.execute(query).fetchone()
    assert row is not None
    return int(row[0])


# ----- the schema is additive, the roles are powerless outside it ------------------------------------------------------------------
async def test_the_migration_only_adds_and_touches_no_existing_table(pg_server: Server) -> None:
    name = unique_name()
    url = pg_server.create_database(name)
    snapshot = (
        "SELECT table_name, column_name, data_type, is_nullable FROM information_schema.columns"
        " WHERE table_schema = 'public' ORDER BY 1, 2"
    )
    try:
        assert await migrate(url, target="0006") == ["0001", "0002", "0003", "0004", "0005", "0006"]
        with psycopg.connect(url, autocommit=True) as c:
            before = c.execute(snapshot).fetchall()
            assert c.execute("SELECT to_regnamespace('research') IS NULL").fetchone() == (True,)
        assert await migrate(url, target="0007") == ["0007"]
        with psycopg.connect(url, autocommit=True) as c:
            assert c.execute(snapshot).fetchall() == before  # not one public column added, removed or retyped
            assert count(c, "SELECT count(*) FROM pg_tables WHERE schemaname = 'research'") >= 12
        assert await migrate(url, target="0007") == []
    finally:
        pg_server.drop_database(name)


def test_the_two_roles_exist_cannot_log_in_and_reach_nothing_outside_research(conn: psycopg.Connection) -> None:
    rows = conn.execute(
        "SELECT rolname, rolcanlogin, rolsuper, rolcreaterole, rolcreatedb, rolbypassrls, rolreplication FROM pg_roles"
        " WHERE rolname = ANY(%s) ORDER BY rolname",
        (list(ROLES),),
    ).fetchall()
    assert [r[0] for r in rows] == sorted(ROLES)
    assert not any(any(r[1:]) for r in rows)  # no login, no superuser, no role creation, no RLS bypass, no replication

    leaks = conn.execute(
        "SELECT r, t, p FROM unnest(%s::text[]) r,"
        " (SELECT format('%%I.%%I', schemaname, tablename) t FROM pg_tables WHERE schemaname = 'public') x,"
        " unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER']) p"
        " WHERE has_table_privilege(r, t, p)",
        (list(ROLES),),
    ).fetchall()
    assert leaks == []
    for role in ROLES:
        assert not count(conn, f"SELECT has_schema_privilege('{role}', 'public', 'CREATE')::int")
        assert not count(conn, f"SELECT has_database_privilege('{role}', current_database(), 'CREATE')::int")


def test_no_column_of_the_research_schema_can_hold_a_secret(conn: psycopg.Connection) -> None:
    rows = conn.execute(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'research'"
    ).fetchall()
    assert rows
    assert [f"{t}.{c}" for t, c in rows if SECRETISH.search(c)] == []


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO research.strategy_version (version_id, strategy_id, version_no, author_kind, author, code_sha256,"
        " dependencies_sha256, param_schema, manifest, artifact_path) VALUES ('x', 's01', 9, 'human', 't', repeat('a', 64),"
        " repeat('a', 64), '{}', '{}', '/etc/strategies/x')",
        "INSERT INTO research.strategy_version (version_id, strategy_id, version_no, author_kind, author, code_sha256,"
        " dependencies_sha256, param_schema, manifest, artifact_path) VALUES ('x', 's01', 9, 'human', 't', repeat('a', 64),"
        " repeat('a', 64), '{}', '{}', 'strategies/../../secret')",
        "INSERT INTO research.strategy_version (version_id, strategy_id, version_no, author_kind, author, code_sha256,"
        " dependencies_sha256, param_schema, manifest, artifact_path) VALUES ('x', 's01', 9, 'human', 't', 'not-a-hash',"
        " repeat('a', 64), '{}', '{}', 'strategies/x')",
        "INSERT INTO research.strategy_version (version_id, strategy_id, version_no, author_kind, author, code_sha256,"
        " dependencies_sha256, param_schema, manifest, artifact_path) VALUES ('x', 's01', 1, 'human', 't', repeat('a', 64),"
        " repeat('a', 64), '{}', '{}', 'strategies/x')",  # duplicate (strategy, version number)
        "INSERT INTO research.strategy (strategy_id, name, author, origin_kind, framework, license_status)"
        " VALUES ('Bad Id!', 'n', 'a', 'zip', 'jesse', 'unknown')",
        "INSERT INTO research.dataset (dataset_id, name, symbol, kind, source, row_count, content_sha256, catalog_path, synthetic)"
        " VALUES ('d9', 'n', 'XAUUSDm', 'quotes', 'synthetic', 1, repeat('a', 64), 'catalog/d9', false)",
        "INSERT INTO research.deployment (deployment_id, version_id, config_id, environment, created_by_kind, created_by)"
        " VALUES ('dp9', 'v1', 'c1', 'LIVE', 'human', 'exhorte')",  # a LIVE deployment without an account
    ],
)
def test_malformed_rows_are_refused_by_the_schema_itself(conn: psycopg.Connection, statement: str) -> None:
    with pytest.raises((errors.CheckViolation, errors.UniqueViolation)):
        conn.execute(statement)


# ----- history is never lost -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE research.strategy_version SET author = 'someone else' WHERE version_id = 'v1'",
        "DELETE FROM research.strategy_version WHERE version_id = 'v1'",
        "TRUNCATE research.strategy_version CASCADE",
        "UPDATE research.strategy_version_status SET status = 'DRAFT' WHERE status = 'APPROVED'",
        "DELETE FROM research.strategy_version_status",
        "TRUNCATE research.strategy_version_status",
        "UPDATE research.strategy_config SET params = '{\"a\": 1}' WHERE config_id = 'c1'",
        "DELETE FROM research.strategy_config",
        "UPDATE research.dataset SET content_sha256 = repeat('b', 64) WHERE dataset_id = 'd1'",
        "DELETE FROM research.dataset",
        "UPDATE research.dataset_partition SET end_ts = '2026-10-01' WHERE partition = 'FINAL_TEST'",
        "DELETE FROM research.dataset_partition WHERE partition = 'FINAL_TEST'",
        "UPDATE research.final_test_access SET reason = 'nothing to see'",
        "DELETE FROM research.final_test_access",
        "TRUNCATE research.final_test_access",
        "UPDATE research.experiment SET hypothesis = 'rewritten after the result'",
        "DELETE FROM research.experiment",
        "UPDATE research.deployment_event SET kind = 'other'",
        "DELETE FROM research.deployment_event",
        "DELETE FROM research.strategy",
        "TRUNCATE research.strategy CASCADE",
        "DELETE FROM research.optimization_study",
        "DELETE FROM research.backtest_run",
        "TRUNCATE research.backtest_run",
        "DELETE FROM research.deployment",
        "TRUNCATE research.deployment CASCADE",
        "DELETE FROM research.deployment_authorization",
        "TRUNCATE research.deployment_authorization",
    ],
)
def test_history_is_never_changed_deleted_or_truncated(conn: psycopg.Connection, statement: str) -> None:
    with pytest.raises(errors.RestrictViolation):
        conn.execute(statement)
    assert count(conn, "SELECT count(*) FROM research.strategy_version") == 1


def test_the_current_status_of_a_version_is_its_latest_row(conn: psycopg.Connection) -> None:
    assert conn.execute("SELECT status FROM research.strategy_version_current WHERE version_id = 'v1'").fetchone() == (
        "APPROVED",
    )
    add_status(conn, "v1", "RETIRED")
    assert conn.execute("SELECT status FROM research.strategy_version_current WHERE version_id = 'v1'").fetchone() == (
        "RETIRED",
    )


# ----- the locked partition ------------------------------------------------------------------------------------------------------
def test_the_locked_partition_comes_after_the_data_used_to_build(conn: psycopg.Connection) -> None:
    add_dataset(conn, "d2", partitions=False)
    conn.execute("INSERT INTO research.dataset_partition VALUES ('d2', 'VALIDATION', '2026-06-01', '2026-09-01')")
    with pytest.raises(errors.CheckViolation):  # FINAL_TEST in the past of VALIDATION
        conn.execute("INSERT INTO research.dataset_partition VALUES ('d2', 'FINAL_TEST', '2026-01-01', '2026-03-01')")
    with pytest.raises(errors.CheckViolation):  # FINAL_TEST overlapping VALIDATION
        conn.execute("INSERT INTO research.dataset_partition VALUES ('d2', 'FINAL_TEST', '2026-08-01', '2026-10-01')")
    with pytest.raises(errors.CheckViolation):  # TRAIN overlapping VALIDATION
        conn.execute("INSERT INTO research.dataset_partition VALUES ('d2', 'TRAIN', '2026-05-01', '2026-07-01')")
    conn.execute("INSERT INTO research.dataset_partition VALUES ('d2', 'TRAIN', '2026-01-01', '2026-06-01')")
    conn.execute("INSERT INTO research.dataset_partition VALUES ('d2', 'FINAL_TEST', '2026-09-01', '2026-11-01')")
    with pytest.raises(errors.UniqueViolation):  # a partition is declared once
        conn.execute("INSERT INTO research.dataset_partition VALUES ('d2', 'FINAL_TEST', '2026-11-01', '2026-12-01')")


def test_a_run_on_the_locked_partition_needs_its_access_registered_first(conn: psycopg.Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        add_run(conn, "r1", "FINAL_TEST")  # no access registered for this run
    add_access(conn, "r_other")
    with pytest.raises(errors.CheckViolation):
        add_run(conn, "r1", "FINAL_TEST")  # an access registered for another run does not count
    add_access(conn, "r1")
    add_run(conn, "r1", "FINAL_TEST")
    with pytest.raises(errors.UniqueViolation):  # one access, one run
        add_access(conn, "r1")


def test_an_optimization_never_reads_the_locked_partition(conn: psycopg.Connection) -> None:
    with pytest.raises(errors.CheckViolation):  # a study cannot even be declared on it
        conn.execute(
            "INSERT INTO research.optimization_study (study_id, experiment_id, version_id, dataset_id, partition, sampler, directions,"
            " optuna_study_name) VALUES ('st2', 'e1', 'v1', 'd1', 'FINAL_TEST', 'tpe', '[\"maximize\"]', 'st2')"
        )
    add_access(conn, "r_trial")
    with pytest.raises(errors.CheckViolation):  # and a trial of a study cannot read it even with an access registered
        add_run(conn, "r_trial", "FINAL_TEST", study="st1")


def test_a_completed_run_must_carry_what_is_needed_to_replay_it(conn: psycopg.Connection) -> None:
    add_run(conn, "r2")
    with pytest.raises(errors.CheckViolation):
        conn.execute("UPDATE research.backtest_run SET status = 'completed', finished_at = now() WHERE run_id = 'r2'")
    conn.execute(
        "UPDATE research.backtest_run SET status = 'completed', finished_at = now(), engine_name = 'nautilus_trader',"
        " engine_version = '2.0.0rc9', seed = 42, manifest = '{\"quotes\": {}}', manifest_sha256 = repeat('c', 64) WHERE run_id = 'r2'"
    )
    assert conn.execute("SELECT status FROM research.backtest_run WHERE run_id = 'r2'").fetchone() == ("completed",)


# ----- deployments: approval and authorization are gates of the database --------------------------------------------------------------
def test_a_demo_deployment_needs_an_approved_version_and_a_valid_authorization(conn: psycopg.Connection) -> None:
    add_version(conn, "v2", no=2)
    add_config(conn, "c2", "v2")
    add_status(conn, "v2", "VALIDATED")
    with pytest.raises(errors.CheckViolation):  # validated is not approved
        add_deployment(conn, "dp2", "DEMO", version="v2", config="c2", kind="human")

    add_deployment(conn, "dp3", "DEMO", kind="human")  # v1 is APPROVED: created, not running
    run = "UPDATE research.deployment SET status = 'running' WHERE deployment_id = 'dp3'"
    with pytest.raises(errors.CheckViolation):
        conn.execute(run)  # no authorization at all
    add_authorization(conn, "a_live", "dp3", "LIVE")
    with pytest.raises(errors.CheckViolation):
        conn.execute(run)  # a LIVE authorization does not start a DEMO deployment
    add_authorization(
        conn, "a_old", "dp3", "DEMO", granted="now() - interval '2 hours'", expires="now() - interval '1 hour'"
    )
    with pytest.raises(errors.CheckViolation):
        conn.execute(run)  # expired
    add_authorization(conn, "a_ok", "dp3", "DEMO")
    conn.execute(run)
    conn.execute("UPDATE research.deployment SET status = 'suspended' WHERE deployment_id = 'dp3'")
    conn.execute(
        "UPDATE research.deployment_authorization SET revoked_at = now(), revoked_by = 'exhorte' WHERE authorization_id = 'a_ok'"
    )
    with pytest.raises(errors.CheckViolation):
        conn.execute(run)  # revoked: it cannot resume


def test_a_deployment_cannot_be_born_running_nor_change_what_it_is(conn: psycopg.Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        conn.execute(
            "INSERT INTO research.deployment (deployment_id, version_id, config_id, environment, account_id, status,"
            " created_by_kind, created_by) VALUES ('dp4', 'v1', 'c1', 'DEMO', '1', 'running', 'human', 'exhorte')"
        )
    for change in ("environment = 'LIVE'", "account_id = '999'", "version_id = 'v1x'", "config_id = 'c9'"):
        with pytest.raises(errors.RestrictViolation):
            conn.execute(f"UPDATE research.deployment SET {change} WHERE deployment_id = 'dp_paper'")


def test_a_live_deployment_needs_a_live_authorization(conn: psycopg.Connection) -> None:
    add_deployment(conn, "dp_live", "LIVE", kind="human")
    start = "UPDATE research.deployment SET status = 'running' WHERE deployment_id = 'dp_live'"
    add_authorization(conn, "a_demo_only", "dp_live", "DEMO")
    with pytest.raises(errors.CheckViolation):
        conn.execute(start)
    add_authorization(conn, "a_live_ok", "dp_live", "LIVE")
    conn.execute(start)


def test_an_authorization_is_never_edited_only_revoked_once(conn: psycopg.Connection) -> None:
    for change in (
        "expires_at = expires_at + interval '30 days'",
        "granted_by = 'someone else'",
        "level = 'LIVE'",
        "note = 'x'",
    ):
        with pytest.raises(errors.RestrictViolation):
            conn.execute(f"UPDATE research.deployment_authorization SET {change} WHERE authorization_id = 'au1'")
    with pytest.raises(errors.RestrictViolation):  # a revocation names who revoked it
        conn.execute("UPDATE research.deployment_authorization SET revoked_at = now() WHERE authorization_id = 'au1'")
    conn.execute(
        "UPDATE research.deployment_authorization SET revoked_at = now(), revoked_by = 'exhorte' WHERE authorization_id = 'au1'"
    )
    with pytest.raises(errors.RestrictViolation):
        conn.execute(
            "UPDATE research.deployment_authorization SET revoked_by = 'another' WHERE authorization_id = 'au1'"
        )


# ----- the boundary: what an agent's role and the research workers' role can and cannot do ------------------------------------------
def test_an_agent_can_propose_and_queue_and_run_simulated_deployments(conn: psycopg.Connection) -> None:
    with as_role(conn, "tradingos_agent"):
        conn.execute(
            "INSERT INTO research.strategy (strategy_id, name, author, origin_kind, framework, license_status)"
            " VALUES ('s_agent', 'idea', 'agent:a1', 'agent', 'tradingos', 'unknown')"
        )
        add_version(conn, "v_agent", strategy="s_agent", kind="agent")
        add_config(conn, "c_agent", "v_agent")
        add_status(
            conn, "v_agent", "DRAFT", "agent"
        )  # since 0008 an agent records DRAFT only (evidence is not its to claim)
        conn.execute(
            "INSERT INTO research.experiment (experiment_id, kind, title, hypothesis, protocol, planned_trials, author_kind, author)"
            " VALUES ('e_agent', 'backtest', 't', 'h', '{}', 1, 'agent', 'agent:a1')"
        )
        add_run(conn, "r_agent", "VALIDATION", by="agent")
        add_deployment(conn, "dp_agent", "SIMULATION", kind="agent")
        conn.execute("UPDATE research.deployment SET status = 'running' WHERE deployment_id = 'dp_agent'")
    assert conn.execute(
        "SELECT status FROM research.strategy_version_current WHERE version_id = 'v_agent'"
    ).fetchone() == ("DRAFT",)


@pytest.mark.parametrize(
    "statement",
    [
        # a version or a status that claims to be someone else's, and the human gestures
        "INSERT INTO research.strategy_version (version_id, strategy_id, version_no, author_kind, author, code_sha256,"
        " dependencies_sha256, param_schema, manifest, artifact_path) VALUES ('vh', 's01', 7, 'human', 'exhorte', repeat('a', 64),"
        " repeat('a', 64), '{}', '{}', 'strategies/vh')",
        "INSERT INTO research.strategy_version_status (version_id, status, actor_kind, actor) VALUES ('v1', 'APPROVED', 'agent', 'a')",
        "INSERT INTO research.strategy_version_status (version_id, status, actor_kind, actor) VALUES ('v1', 'DEPLOYED', 'agent', 'a')",
        "INSERT INTO research.strategy_version_status (version_id, status, actor_kind, actor) VALUES ('v1', 'RETIRED', 'agent', 'a')",
        "INSERT INTO research.strategy_version_status (version_id, status, actor_kind, actor) VALUES ('v1', 'DRAFT', 'human', 'exhorte')",
        # authorizations
        "INSERT INTO research.deployment_authorization (authorization_id, deployment_id, level, granted_by, expires_at)"
        " VALUES ('au_x', 'dp_demo', 'LIVE', 'exhorte', now() + interval '1 day')",
        "UPDATE research.deployment_authorization SET revoked_at = now(), revoked_by = 'agent'",
        "DELETE FROM research.deployment_authorization",
        # real-money environments, and changing what a deployment is
        "INSERT INTO research.deployment (deployment_id, version_id, config_id, environment, account_id, created_by_kind, created_by)"
        " VALUES ('dp_x', 'v1', 'c1', 'DEMO', '1', 'agent', 'agent')",
        "INSERT INTO research.deployment (deployment_id, version_id, config_id, environment, account_id, created_by_kind, created_by)"
        " VALUES ('dp_x', 'v1', 'c1', 'LIVE', '1', 'agent', 'agent')",
        "INSERT INTO research.deployment (deployment_id, version_id, config_id, environment, created_by_kind, created_by)"
        " VALUES ('dp_x', 'v1', 'c1', 'PAPER', 'human', 'exhorte')",
        "UPDATE research.deployment SET environment = 'LIVE' WHERE deployment_id = 'dp_paper'",
        "UPDATE research.deployment SET account_id = '1' WHERE deployment_id = 'dp_paper'",
        # data, partitions and the locked window
        "INSERT INTO research.dataset (dataset_id, name, symbol, kind, source, row_count, content_sha256, catalog_path, synthetic)"
        " VALUES ('d_x', 'n', 'XAUUSDm', 'quotes', 'synthetic', 1, repeat('a', 64), 'catalog/x', true)",
        "INSERT INTO research.dataset_partition VALUES ('d1', 'TRAIN', '2025-01-01', '2025-02-01')",
        "INSERT INTO research.final_test_access (dataset_id, version_id, config_id, run_id, actor_kind, actor, reason)"
        " VALUES ('d1', 'v1', 'c1', 'r_peek', 'agent', 'agent:a1', 'just looking')",
        "INSERT INTO research.backtest_run (run_id, version_id, config_id, dataset_id, partition, requested_by_kind, requested_by)"
        " VALUES ('r_agent_final', 'v1', 'c1', 'd1', 'FINAL_TEST', 'agent', 'agent:a1')",
        # a run's results are the workers' to write, never the agent's
        "UPDATE research.backtest_run SET status = 'failed' WHERE run_id = 'r_train'",
        "UPDATE research.backtest_run SET partition = 'TRAIN' WHERE run_id = 'r_train'",
        # nothing outside `research`: rules, accounts, orders, migrations
        "SELECT * FROM accounts",
        "SELECT * FROM account_rule_versions",
        "SELECT * FROM execution_commands",
        "INSERT INTO account_rule_versions SELECT * FROM account_rule_versions",
        "UPDATE accounts SET account_id = account_id",
        "SELECT * FROM schema_migrations",
        "CREATE TABLE public.a_table_of_its_own (x integer)",
        "CREATE TABLE research.a_table_of_its_own (x integer)",
    ],
)
def test_an_agent_cannot_cross_the_financial_boundary(conn: psycopg.Connection, statement: str) -> None:
    add_access(
        conn, "r_agent_final"
    )  # so that the refusal of the run above is the role's, not the missing-access trigger's
    with as_role(conn, "tradingos_agent"), pytest.raises(errors.InsufficientPrivilege):
        conn.execute(statement)


def test_an_agent_cannot_see_the_locked_partitions_results_nor_start_a_demo_deployment(
    conn: psycopg.Connection,
) -> None:
    assert count(conn, "SELECT count(*) FROM research.backtest_run WHERE partition = 'FINAL_TEST'") == 1
    with as_role(conn, "tradingos_agent"):
        assert count(conn, "SELECT count(*) FROM research.backtest_run WHERE partition = 'FINAL_TEST'") == 0
        assert count(conn, "SELECT count(*) FROM research.backtest_run") == 1  # the rest is visible
        # the row of a DEMO deployment is not even visible to an agent's UPDATE: nothing changes, nothing is raised
        cur = conn.execute("UPDATE research.deployment SET status = 'running' WHERE deployment_id = 'dp_demo'")
        assert cur.rowcount == 0
    assert conn.execute("SELECT status FROM research.deployment WHERE deployment_id = 'dp_demo'").fetchone() == (
        "created",
    )


def test_research_workers_register_data_and_finish_runs_but_never_authorize_or_approve(
    conn: psycopg.Connection,
) -> None:
    with as_role(conn, "tradingos_research"):
        add_dataset(conn, "d_new")
        add_run(conn, "r_w", "VALIDATION", by="system")
        conn.execute("UPDATE research.backtest_run SET status = 'running', started_at = now() WHERE run_id = 'r_w'")
        conn.execute(
            "UPDATE research.backtest_run SET status = 'completed', finished_at = now(), engine_name = 'nautilus_trader',"
            " engine_version = '2.0.0rc9', manifest = '{}', manifest_sha256 = repeat('d', 64) WHERE run_id = 'r_w'"
        )
        add_status(conn, "v1", "BACKTESTED", "system")  # VALIDATED is the owning role's since 0008
        add_deployment(conn, "dp_w", "PAPER")
        assert (
            count(conn, "SELECT count(*) FROM research.backtest_run WHERE partition = 'FINAL_TEST'") == 1
        )  # may read the result
        add_access(conn, "r_w_final")  # a worker registers an access on a human's behalf...
        add_run(conn, "r_w_final", "FINAL_TEST", by="system")  # ...and then the run itself passes the database's gate
    assert conn.execute("SELECT status FROM research.backtest_run WHERE run_id = 'r_w'").fetchone() == ("completed",)


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO research.deployment_authorization (authorization_id, deployment_id, level, granted_by, expires_at)"
        " VALUES ('au_w', 'dp_demo', 'LIVE', 'worker', now() + interval '1 day')",
        "UPDATE research.deployment_authorization SET revoked_at = now(), revoked_by = 'worker'",
        "INSERT INTO research.strategy_version_status (version_id, status, actor_kind, actor) VALUES ('v1', 'APPROVED', 'system', 'w')",
        "INSERT INTO research.deployment (deployment_id, version_id, config_id, environment, account_id, created_by_kind, created_by)"
        " VALUES ('dp_w2', 'v1', 'c1', 'DEMO', '1', 'system', 'w')",
        "INSERT INTO research.deployment (deployment_id, version_id, config_id, environment, account_id, created_by_kind, created_by)"
        " VALUES ('dp_w2', 'v1', 'c1', 'LIVE', '1', 'system', 'w')",
        "UPDATE research.deployment SET environment = 'LIVE' WHERE deployment_id = 'dp_paper'",
        "UPDATE research.backtest_run SET version_id = 'v1', dataset_id = 'd1' WHERE run_id = 'r_train'",
        "INSERT INTO research.strategy_version (version_id, strategy_id, version_no, author_kind, author, code_sha256,"
        " dependencies_sha256, param_schema, manifest, artifact_path) VALUES ('vh', 's01', 7, 'human', 'exhorte', repeat('a', 64),"
        " repeat('a', 64), '{}', '{}', 'strategies/vh')",
        "SELECT * FROM accounts",
        "SELECT * FROM account_rule_versions",
        "INSERT INTO account_rule_versions SELECT * FROM account_rule_versions",
        "SELECT * FROM schema_migrations",
    ],
)
def test_research_workers_cannot_cross_the_financial_boundary_either(conn: psycopg.Connection, statement: str) -> None:
    with as_role(conn, "tradingos_research"), pytest.raises(errors.InsufficientPrivilege):
        conn.execute(statement)
