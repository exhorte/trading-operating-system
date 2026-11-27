-- 0007 research schema — the strategy platform's own data (ADR 0046 to 0050; design: docs/strategy-platform/09_TARGET_ARCHITECTURE_V2.md §10).
--
-- A separate schema, `research`, so nothing here can collide with the core's tables (the old backtest_* and holdout_* tables are still in
-- the real database and are not touched). Additive: it creates a schema, two roles, tables, triggers and a view, and changes nothing that
-- exists. Not applied to the real database before the owner decides to (plan 10, lot I2).
--
-- WHAT THE DATABASE ENFORCES, so that it does not depend on an instruction (ADR 0048):
--   * history is append-only: a strategy version, a configuration, a status, a dataset, a partition, an experiment, a final-test access
--     and a deployment event can never be updated, deleted or truncated; nothing experimental is ever lost (directive §7);
--   * the FINAL_TEST partition is locked (ADR 0047): it must come after TRAIN and VALIDATION in time, a run on it needs an access row
--     registered for that very run, an optimization trial can never read it, and an agent can neither read nor queue a run on it;
--   * a DEMO or LIVE deployment is created only for an APPROVED version, and starts only under a valid authorization of its own level
--     (granted, not revoked, not expired) — a row that only a human gesture (the owning role) can write;
--   * the two roles below cannot reach a single table outside `research`: no risk rule, no account, no secret, no execution command.
--
-- WHAT THE SERVICES STILL OWN: that a human is behind an authorization or an approval (the cockpit's token), expiry of an authorization
-- while a deployment is already running (the runtime stops it), that a partition fits inside its dataset's dates, and the content of the
-- JSON columns. The database refuses what it can refuse; it does not pretend to be the whole control.
--
-- ROLES. `tradingos_research` (research workers) and `tradingos_agent` (what an agent's tools connect as) are NOLOGIN privilege roles: no
-- password lives here, and none ever will. A human creates the login roles and their passwords outside this file, e.g.
--     CREATE ROLE <login> LOGIN PASSWORD '<kept in the OS keyring>' IN ROLE tradingos_agent;
-- The owning role — the one the core connects as — keeps every right: it is the human gesture and the core.
--
-- No foreign key points at the core's tables: a TRUNCATE ... CASCADE of those (the test fixture does it) would otherwise reach this history.

CREATE SCHEMA IF NOT EXISTS research;
COMMENT ON SCHEMA research IS 'Strategy platform: library, datasets, experiments, runs, deployments (ADR 0046-0050). History is append-only.';

-- Cluster-level roles. Creating them needs CREATEROLE: without it this migration FAILS (fail closed) rather than leaving the platform
-- running without its boundary.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tradingos_research') THEN
        CREATE ROLE tradingos_research NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tradingos_agent') THEN
        CREATE ROLE tradingos_agent NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
    END IF;
END
$$;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- Library: a strategy, its immutable versions, their configurations, and the status history of each version.

CREATE TABLE IF NOT EXISTS research.strategy (
    strategy_id    text PRIMARY KEY CHECK (strategy_id ~ '^[a-z0-9][a-z0-9_-]{0,62}$'),
    name           text NOT NULL CHECK (length(btrim(name)) > 0),
    description    text NOT NULL DEFAULT '',
    author         text NOT NULL,
    origin_kind    text NOT NULL CHECK (origin_kind IN ('builtin', 'zip', 'file', 'git', 'agent')),
    origin_ref     text,
    framework      text NOT NULL CHECK (framework IN ('tradingos', 'nautilus', 'jesse', 'backtrader', 'freqtrade', 'other')),
    license_spdx   text,
    license_status text NOT NULL CHECK (license_status IN ('permissive', 'copyleft', 'declared_by_user', 'unknown', 'incompatible')),
    created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS research.strategy_version (
    version_id          text PRIMARY KEY,
    strategy_id         text NOT NULL REFERENCES research.strategy (strategy_id),
    version_no          integer NOT NULL CHECK (version_no >= 1),
    parent_version_id   text REFERENCES research.strategy_version (version_id),
    author_kind         text NOT NULL CHECK (author_kind IN ('human', 'agent', 'system')),
    author              text NOT NULL,
    code_sha256         text NOT NULL CHECK (code_sha256 ~ '^[0-9a-f]{64}$'),
    dependencies_sha256 text NOT NULL CHECK (dependencies_sha256 ~ '^[0-9a-f]{64}$'),
    param_schema        jsonb NOT NULL,
    manifest            jsonb NOT NULL,
    -- where the immutable code snapshot lives, relative to the platform's own folder: never absolute, never going up
    artifact_path       text NOT NULL CHECK (artifact_path !~ '^([A-Za-z]:|[/\\])' AND artifact_path !~ '\.\.'),
    created_at          timestamptz NOT NULL DEFAULT now(),
    UNIQUE (strategy_id, version_no)
);

CREATE TABLE IF NOT EXISTS research.strategy_version_status (
    status_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_id  text NOT NULL REFERENCES research.strategy_version (version_id),
    status      text NOT NULL CHECK (status IN ('DRAFT', 'INSPECTED', 'BACKTESTED', 'VALIDATED', 'APPROVED', 'DEPLOYED', 'RETIRED')),
    actor_kind  text NOT NULL CHECK (actor_kind IN ('human', 'agent', 'system')),
    actor       text NOT NULL,
    note        text NOT NULL DEFAULT '',
    recorded_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_strategy_version_status_version ON research.strategy_version_status (version_id, status_id DESC);

-- The current status of each version = its latest row. APPROVED, DEPLOYED and RETIRED are human gestures (the owning role).
CREATE OR REPLACE VIEW research.strategy_version_current AS
SELECT DISTINCT ON (version_id) version_id, status, actor_kind, actor, recorded_at
FROM research.strategy_version_status
ORDER BY version_id, status_id DESC;

CREATE TABLE IF NOT EXISTS research.strategy_config (
    config_id     text PRIMARY KEY,
    version_id    text NOT NULL REFERENCES research.strategy_version (version_id),
    params        jsonb NOT NULL,
    config_sha256 text NOT NULL CHECK (config_sha256 ~ '^[0-9a-f]{64}$'),
    label         text NOT NULL DEFAULT '',
    author_kind   text NOT NULL CHECK (author_kind IN ('human', 'agent', 'system')),
    author        text NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (version_id, config_sha256)
);

-- ---------------------------------------------------------------------------------------------------------------------------------
-- Data: a dataset (its bytes live in the Parquet catalog, here only its identity and fingerprint) and its three partitions.

CREATE TABLE IF NOT EXISTS research.dataset (
    dataset_id     text PRIMARY KEY,
    name           text NOT NULL CHECK (length(btrim(name)) > 0),
    symbol         text NOT NULL,
    kind           text NOT NULL CHECK (kind IN ('quotes', 'trades', 'bars')),
    source         text NOT NULL CHECK (source IN ('mt5', 'csv', 'parquet', 'synthetic')),
    source_detail  jsonb NOT NULL DEFAULT '{}',
    timezone       text NOT NULL DEFAULT 'UTC',
    row_count      bigint NOT NULL CHECK (row_count >= 0),
    first_ts       timestamptz,
    last_ts        timestamptz,
    content_sha256 text NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
    catalog_path   text NOT NULL CHECK (catalog_path !~ '^([A-Za-z]:|[/\\])' AND catalog_path !~ '\.\.'),
    quality        jsonb NOT NULL DEFAULT '{}',
    synthetic      boolean NOT NULL DEFAULT false,
    created_at     timestamptz NOT NULL DEFAULT now(),
    CHECK (source <> 'synthetic' OR synthetic)
);

CREATE TABLE IF NOT EXISTS research.dataset_partition (
    dataset_id text NOT NULL REFERENCES research.dataset (dataset_id),
    partition  text NOT NULL CHECK (partition IN ('TRAIN', 'VALIDATION', 'FINAL_TEST')),
    start_ts   timestamptz NOT NULL,
    end_ts     timestamptz NOT NULL,
    PRIMARY KEY (dataset_id, partition),
    CHECK (end_ts > start_ts)
);

CREATE OR REPLACE FUNCTION research.partition_rank(partition text) RETURNS integer LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE partition WHEN 'TRAIN' THEN 1 WHEN 'VALIDATION' THEN 2 WHEN 'FINAL_TEST' THEN 3 END
$$;

-- TRAIN comes first in time, then VALIDATION, then FINAL_TEST: the locked window is never in the past of the data used to build.
CREATE OR REPLACE FUNCTION research.check_partition() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    other record;
BEGIN
    FOR other IN SELECT partition, start_ts, end_ts FROM research.dataset_partition WHERE dataset_id = NEW.dataset_id LOOP
        CONTINUE WHEN other.partition = NEW.partition;  -- declared twice: the primary key says so, with its own message
        IF research.partition_rank(NEW.partition) > research.partition_rank(other.partition) THEN
            IF NEW.start_ts < other.end_ts THEN
                RAISE EXCEPTION 'partition % of dataset % must start after % ends', NEW.partition, NEW.dataset_id, other.partition
                    USING ERRCODE = 'check_violation';
            END IF;
        ELSIF NEW.end_ts > other.start_ts THEN
            RAISE EXCEPTION 'partition % of dataset % must end before % starts', NEW.partition, NEW.dataset_id, other.partition
                USING ERRCODE = 'check_violation';
        END IF;
    END LOOP;
    RETURN NEW;
END
$$;
CREATE OR REPLACE TRIGGER dataset_partition_order BEFORE INSERT ON research.dataset_partition
    FOR EACH ROW EXECUTE FUNCTION research.check_partition();

-- Every read of the locked partition is a row, written before the run that reads it: who, why, which version and configuration.
CREATE TABLE IF NOT EXISTS research.final_test_access (
    access_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_id  text NOT NULL,
    partition   text NOT NULL DEFAULT 'FINAL_TEST' CHECK (partition = 'FINAL_TEST'),
    version_id  text NOT NULL REFERENCES research.strategy_version (version_id),
    config_id   text NOT NULL REFERENCES research.strategy_config (config_id),
    run_id      text NOT NULL,
    actor_kind  text NOT NULL CHECK (actor_kind IN ('human', 'agent', 'system')),
    actor       text NOT NULL,
    reason      text NOT NULL CHECK (length(btrim(reason)) > 0),
    accessed_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (dataset_id, partition) REFERENCES research.dataset_partition (dataset_id, partition),
    UNIQUE (run_id)
);

-- ---------------------------------------------------------------------------------------------------------------------------------
-- Experiments, optimization studies and runs (ADR 0047). The hypothesis, the protocol and the planned number of trials are written
-- BEFORE the experiment runs and never change.

CREATE TABLE IF NOT EXISTS research.experiment (
    experiment_id  text PRIMARY KEY,
    kind           text NOT NULL CHECK (kind IN ('backtest', 'optimization', 'walk_forward', 'monte_carlo', 'stress', 'comparison')),
    title          text NOT NULL CHECK (length(btrim(title)) > 0),
    hypothesis     text NOT NULL CHECK (length(btrim(hypothesis)) > 0),
    protocol       jsonb NOT NULL,
    planned_trials integer NOT NULL CHECK (planned_trials >= 1),
    author_kind    text NOT NULL CHECK (author_kind IN ('human', 'agent', 'system')),
    author         text NOT NULL,
    registered_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS research.optimization_study (
    study_id          text PRIMARY KEY,
    experiment_id     text NOT NULL REFERENCES research.experiment (experiment_id),
    version_id        text NOT NULL REFERENCES research.strategy_version (version_id),
    dataset_id        text NOT NULL,
    partition         text NOT NULL CHECK (partition IN ('TRAIN', 'VALIDATION')),  -- an optimization never reads FINAL_TEST
    sampler           text NOT NULL,
    directions        jsonb NOT NULL,
    optuna_study_name text NOT NULL,
    status            text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'completed', 'failed')),
    started_at        timestamptz NOT NULL DEFAULT now(),
    finished_at       timestamptz,
    FOREIGN KEY (dataset_id, partition) REFERENCES research.dataset_partition (dataset_id, partition)
);

CREATE TABLE IF NOT EXISTS research.backtest_run (
    run_id            text PRIMARY KEY,
    experiment_id     text REFERENCES research.experiment (experiment_id),
    study_id          text REFERENCES research.optimization_study (study_id),
    version_id        text NOT NULL REFERENCES research.strategy_version (version_id),
    config_id         text NOT NULL REFERENCES research.strategy_config (config_id),
    dataset_id        text NOT NULL,
    partition         text NOT NULL,
    requested_by_kind text NOT NULL CHECK (requested_by_kind IN ('human', 'agent', 'system')),
    requested_by      text NOT NULL,
    status            text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'completed', 'failed')),
    queued_at         timestamptz NOT NULL DEFAULT now(),
    started_at        timestamptz,
    finished_at       timestamptz,
    -- filled when the run starts and finishes: a completed run that cannot be replayed identically is not a result (ADR 0047 §4)
    engine_name       text,
    engine_version    text,
    seed              bigint,
    manifest          jsonb,
    manifest_sha256   text CHECK (manifest_sha256 ~ '^[0-9a-f]{64}$'),
    final_balance     double precision,
    summary           jsonb NOT NULL DEFAULT '{}',
    error             text,
    FOREIGN KEY (dataset_id, partition) REFERENCES research.dataset_partition (dataset_id, partition),
    CHECK (status <> 'completed' OR (manifest IS NOT NULL AND manifest_sha256 IS NOT NULL AND engine_name IS NOT NULL
                                     AND engine_version IS NOT NULL AND finished_at IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS idx_backtest_run_version ON research.backtest_run (version_id, queued_at DESC);

CREATE OR REPLACE FUNCTION research.check_backtest_run() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.partition = 'FINAL_TEST' THEN
        IF NEW.study_id IS NOT NULL THEN
            RAISE EXCEPTION 'an optimization trial never reads FINAL_TEST (run %)', NEW.run_id USING ERRCODE = 'check_violation';
        END IF;
        IF NOT EXISTS (
            SELECT 1 FROM research.final_test_access a
            WHERE a.run_id = NEW.run_id AND a.dataset_id = NEW.dataset_id AND a.version_id = NEW.version_id AND a.config_id = NEW.config_id
        ) THEN
            RAISE EXCEPTION 'reading FINAL_TEST needs an access registered first for this run (research.final_test_access, run %)',
                NEW.run_id USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END
$$;
CREATE OR REPLACE TRIGGER backtest_run_final_test_gate BEFORE INSERT ON research.backtest_run
    FOR EACH ROW EXECUTE FUNCTION research.check_backtest_run();

-- ---------------------------------------------------------------------------------------------------------------------------------
-- Deployments (ADR 0049): a version + a configuration in an environment, on an account for DEMO and LIVE.

CREATE TABLE IF NOT EXISTS research.deployment (
    deployment_id   text PRIMARY KEY,
    version_id      text NOT NULL REFERENCES research.strategy_version (version_id),
    config_id       text NOT NULL REFERENCES research.strategy_config (config_id),
    environment     text NOT NULL CHECK (environment IN ('BACKTEST', 'SIMULATION', 'PAPER', 'DEMO', 'LIVE')),
    account_id      text,
    -- the strategy-level allocation: one more ceiling in the minimum of the risk allowance, never a permission to exceed the account's
    allocation      jsonb NOT NULL DEFAULT '{}',
    status          text NOT NULL DEFAULT 'created' CHECK (status IN ('created', 'running', 'suspended', 'stopped', 'failed')),
    created_by_kind text NOT NULL CHECK (created_by_kind IN ('human', 'agent', 'system')),
    created_by      text NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    CHECK ((environment IN ('DEMO', 'LIVE')) = (account_id IS NOT NULL))
);

-- The authorization is a row of its own, written by the owning role only. It is revocable and expires; it is never edited.
CREATE TABLE IF NOT EXISTS research.deployment_authorization (
    authorization_id text PRIMARY KEY,
    deployment_id    text NOT NULL REFERENCES research.deployment (deployment_id),
    level            text NOT NULL CHECK (level IN ('DEMO', 'LIVE')),
    granted_by       text NOT NULL CHECK (length(btrim(granted_by)) > 0),
    granted_at       timestamptz NOT NULL DEFAULT now(),
    expires_at       timestamptz NOT NULL,
    note             text NOT NULL DEFAULT '',
    revoked_at       timestamptz,
    revoked_by       text,
    CHECK (expires_at > granted_at),
    CHECK ((revoked_at IS NULL) = (revoked_by IS NULL))
);

CREATE TABLE IF NOT EXISTS research.deployment_event (
    event_id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    deployment_id text NOT NULL REFERENCES research.deployment (deployment_id),
    kind          text NOT NULL,
    detail        jsonb NOT NULL DEFAULT '{}',
    actor_kind    text NOT NULL CHECK (actor_kind IN ('human', 'agent', 'system')),
    actor         text NOT NULL,
    occurred_at   timestamptz NOT NULL DEFAULT now()
);

CREATE OR REPLACE FUNCTION research.check_deployment() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF (NEW.deployment_id, NEW.version_id, NEW.config_id, NEW.environment, NEW.account_id)
           IS DISTINCT FROM (OLD.deployment_id, OLD.version_id, OLD.config_id, OLD.environment, OLD.account_id) THEN
            RAISE EXCEPTION 'a deployment keeps its version, configuration, environment and account for life: create a new one'
                USING ERRCODE = 'restrict_violation';
        END IF;
        NEW.updated_at := now();
    END IF;
    IF NEW.environment IN ('DEMO', 'LIVE') THEN
        IF TG_OP = 'INSERT' AND coalesce(
            (SELECT status FROM research.strategy_version_current WHERE version_id = NEW.version_id), '') NOT IN ('APPROVED', 'DEPLOYED') THEN
            RAISE EXCEPTION 'version % is not APPROVED: a % deployment needs a human approval first', NEW.version_id, NEW.environment
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.status = 'running' AND (TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM 'running') THEN
            IF NOT EXISTS (
                SELECT 1 FROM research.deployment_authorization a
                WHERE a.deployment_id = NEW.deployment_id AND a.level = NEW.environment
                  AND a.revoked_at IS NULL AND a.expires_at > now()
            ) THEN
                RAISE EXCEPTION 'deployment % cannot run in %: no valid authorization (granted, not revoked, not expired)',
                    NEW.deployment_id, NEW.environment USING ERRCODE = 'check_violation';
            END IF;
        END IF;
    END IF;
    RETURN NEW;
END
$$;
CREATE OR REPLACE TRIGGER deployment_gate BEFORE INSERT OR UPDATE ON research.deployment
    FOR EACH ROW EXECUTE FUNCTION research.check_deployment();

-- Only a revocation may change an authorization, and only once.
CREATE OR REPLACE FUNCTION research.check_authorization_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.authorization_id, NEW.deployment_id, NEW.level, NEW.granted_by, NEW.granted_at, NEW.expires_at, NEW.note)
       IS DISTINCT FROM (OLD.authorization_id, OLD.deployment_id, OLD.level, OLD.granted_by, OLD.granted_at, OLD.expires_at, OLD.note) THEN
        RAISE EXCEPTION 'an authorization is never edited: revoke it and grant a new one' USING ERRCODE = 'restrict_violation';
    END IF;
    IF OLD.revoked_at IS NOT NULL OR NEW.revoked_at IS NULL OR NEW.revoked_by IS NULL THEN
        RAISE EXCEPTION 'an authorization can only be revoked, once' USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END
$$;
CREATE OR REPLACE TRIGGER deployment_authorization_revocation BEFORE UPDATE ON research.deployment_authorization
    FOR EACH ROW EXECUTE FUNCTION research.check_authorization_update();

-- ---------------------------------------------------------------------------------------------------------------------------------
-- History is never lost: append-only tables refuse UPDATE, DELETE and TRUNCATE; the others refuse DELETE and TRUNCATE.

CREATE OR REPLACE FUNCTION research.refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'research.% is append-only: % refused (add a new row instead)', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'restrict_violation';
END
$$;

CREATE OR REPLACE FUNCTION research.refuse_delete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'research.% is never deleted from: % refused', TG_TABLE_NAME, TG_OP USING ERRCODE = 'restrict_violation';
END
$$;

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['strategy_version', 'strategy_version_status', 'strategy_config', 'dataset', 'dataset_partition',
                             'final_test_access', 'experiment', 'deployment_event'] LOOP
        EXECUTE format('CREATE OR REPLACE TRIGGER %I BEFORE UPDATE OR DELETE ON research.%I FOR EACH ROW EXECUTE FUNCTION research.refuse_change()',
                       t || '_append_only', t);
        EXECUTE format('CREATE OR REPLACE TRIGGER %I BEFORE TRUNCATE ON research.%I FOR EACH STATEMENT EXECUTE FUNCTION research.refuse_change()',
                       t || '_no_truncate', t);
    END LOOP;
    FOREACH t IN ARRAY ARRAY['strategy', 'optimization_study', 'backtest_run', 'deployment', 'deployment_authorization'] LOOP
        EXECUTE format('CREATE OR REPLACE TRIGGER %I BEFORE DELETE ON research.%I FOR EACH ROW EXECUTE FUNCTION research.refuse_delete()',
                       t || '_no_delete', t);
        EXECUTE format('CREATE OR REPLACE TRIGGER %I BEFORE TRUNCATE ON research.%I FOR EACH STATEMENT EXECUTE FUNCTION research.refuse_delete()',
                       t || '_no_truncate', t);
    END LOOP;
END
$$;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- Privileges. The two roles reach `research` and nothing else; inside it they only get what their job needs.

REVOKE ALL ON SCHEMA research FROM PUBLIC;
GRANT USAGE ON SCHEMA research TO tradingos_research, tradingos_agent;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM tradingos_research, tradingos_agent;
REVOKE CREATE ON SCHEMA public FROM tradingos_research, tradingos_agent;

GRANT SELECT ON ALL TABLES IN SCHEMA research TO tradingos_research, tradingos_agent;

-- research workers: register data and versions, queue and finish runs, create simulated deployments. Never an authorization.
GRANT INSERT ON research.strategy, research.strategy_version, research.strategy_version_status, research.strategy_config,
                research.dataset, research.dataset_partition, research.final_test_access, research.experiment,
                research.optimization_study, research.backtest_run, research.deployment TO tradingos_research;
GRANT UPDATE (status, started_at, finished_at, engine_name, engine_version, seed, manifest, manifest_sha256, final_balance,
              summary, error) ON research.backtest_run TO tradingos_research;
GRANT UPDATE (status, finished_at) ON research.optimization_study TO tradingos_research;

-- an agent's tools: propose versions, configurations, experiments and studies, queue runs, create simulated deployments.
-- No dataset, no partition, no final-test access, no authorization, and no way to finish or edit a run.
GRANT INSERT ON research.strategy, research.strategy_version, research.strategy_version_status, research.strategy_config,
                research.experiment, research.optimization_study, research.backtest_run, research.deployment TO tradingos_agent;

GRANT UPDATE (status, allocation, updated_at) ON research.deployment TO tradingos_research, tradingos_agent;

-- Row-level security, on the four tables where WHAT is written matters as much as WHETHER. The owning role bypasses it (it is the core
-- and the human gesture); the two roles do not.
ALTER TABLE research.strategy_version        ENABLE ROW LEVEL SECURITY;
ALTER TABLE research.strategy_version_status ENABLE ROW LEVEL SECURITY;
ALTER TABLE research.backtest_run            ENABLE ROW LEVEL SECURITY;
ALTER TABLE research.deployment              ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS read_all ON research.strategy_version;
DROP POLICY IF EXISTS agent_insert ON research.strategy_version;
DROP POLICY IF EXISTS research_insert ON research.strategy_version;
CREATE POLICY read_all ON research.strategy_version FOR SELECT TO tradingos_research, tradingos_agent USING (true);
CREATE POLICY agent_insert ON research.strategy_version FOR INSERT TO tradingos_agent WITH CHECK (author_kind = 'agent');
CREATE POLICY research_insert ON research.strategy_version FOR INSERT TO tradingos_research
    WITH CHECK (author_kind IN ('agent', 'system'));

-- APPROVED, DEPLOYED and RETIRED are not in these lists: only the owning role writes them.
DROP POLICY IF EXISTS read_all ON research.strategy_version_status;
DROP POLICY IF EXISTS agent_insert ON research.strategy_version_status;
DROP POLICY IF EXISTS research_insert ON research.strategy_version_status;
CREATE POLICY read_all ON research.strategy_version_status FOR SELECT TO tradingos_research, tradingos_agent USING (true);
CREATE POLICY agent_insert ON research.strategy_version_status FOR INSERT TO tradingos_agent
    WITH CHECK (actor_kind = 'agent' AND status IN ('DRAFT', 'INSPECTED', 'BACKTESTED', 'VALIDATED'));
CREATE POLICY research_insert ON research.strategy_version_status FOR INSERT TO tradingos_research
    WITH CHECK (actor_kind IN ('agent', 'system') AND status IN ('DRAFT', 'INSPECTED', 'BACKTESTED', 'VALIDATED'));

-- An agent neither reads nor queues anything on the locked partition: its result would leak into the loop that tunes against it.
DROP POLICY IF EXISTS read_research ON research.backtest_run;
DROP POLICY IF EXISTS read_agent ON research.backtest_run;
DROP POLICY IF EXISTS agent_insert ON research.backtest_run;
DROP POLICY IF EXISTS research_insert ON research.backtest_run;
DROP POLICY IF EXISTS research_update ON research.backtest_run;
CREATE POLICY read_research ON research.backtest_run FOR SELECT TO tradingos_research USING (true);
CREATE POLICY read_agent ON research.backtest_run FOR SELECT TO tradingos_agent USING (partition <> 'FINAL_TEST');
CREATE POLICY agent_insert ON research.backtest_run FOR INSERT TO tradingos_agent
    WITH CHECK (partition <> 'FINAL_TEST' AND requested_by_kind = 'agent');
CREATE POLICY research_insert ON research.backtest_run FOR INSERT TO tradingos_research
    WITH CHECK (requested_by_kind IN ('agent', 'system'));
CREATE POLICY research_update ON research.backtest_run FOR UPDATE TO tradingos_research USING (true) WITH CHECK (true);

-- Neither role can create, start or change a DEMO or LIVE deployment: only the simulated environments are theirs.
DROP POLICY IF EXISTS read_all ON research.deployment;
DROP POLICY IF EXISTS agent_insert ON research.deployment;
DROP POLICY IF EXISTS research_insert ON research.deployment;
DROP POLICY IF EXISTS agent_update ON research.deployment;
DROP POLICY IF EXISTS research_update ON research.deployment;
CREATE POLICY read_all ON research.deployment FOR SELECT TO tradingos_research, tradingos_agent USING (true);
CREATE POLICY agent_insert ON research.deployment FOR INSERT TO tradingos_agent
    WITH CHECK (environment IN ('BACKTEST', 'SIMULATION', 'PAPER') AND created_by_kind = 'agent');
CREATE POLICY research_insert ON research.deployment FOR INSERT TO tradingos_research
    WITH CHECK (environment IN ('BACKTEST', 'SIMULATION', 'PAPER') AND created_by_kind IN ('agent', 'system'));
CREATE POLICY agent_update ON research.deployment FOR UPDATE TO tradingos_agent
    USING (environment IN ('BACKTEST', 'SIMULATION', 'PAPER') AND created_by_kind = 'agent')
    WITH CHECK (environment IN ('BACKTEST', 'SIMULATION', 'PAPER') AND created_by_kind = 'agent');
CREATE POLICY research_update ON research.deployment FOR UPDATE TO tradingos_research
    USING (environment IN ('BACKTEST', 'SIMULATION', 'PAPER')) WITH CHECK (environment IN ('BACKTEST', 'SIMULATION', 'PAPER'));

COMMENT ON TABLE research.strategy_version IS 'Immutable. A change of code, dependencies or parameter schema is a new version.';
COMMENT ON TABLE research.final_test_access IS 'Append-only register of every read of a FINAL_TEST partition (ADR 0047): written before the run.';
COMMENT ON TABLE research.deployment_authorization IS 'Written by the owning role only (a human gesture). Revocable, expiring, never edited (ADR 0048, 0049).';
