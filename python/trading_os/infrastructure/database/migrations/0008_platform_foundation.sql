-- 0008 platform foundation, part 1 — lot C5 (ADR 0051; design: docs/strategy-platform/16_DATA_MODEL_AND_DATABASE_DESIGN.md §4.1).
--
-- Additive. It adds to the `research` schema the job queue, the dataset status history and the experiment conclusions; it creates the
-- `optuna` schema; it narrows what the two privilege roles of 0007 may write as a version status; and it makes the core's two audit
-- journals (`events`, `command_transitions`) append-only in the database itself, as 0007 did for the platform's history. No column of
-- an existing table is added, removed or retyped. The `governance` schema (part 2) comes with lot C6.
--
-- WHAT THE DATABASE ENFORCES HERE:
--   * a job is unique per (kind, idempotency key): the same request twice is the same job; a leased job always names its worker and the
--     end of its lease; no job is ever deleted (a manual script purges old succeeded ones, later);
--   * an agent's tools only see and queue their own jobs, of the kinds open to agents, at a priority below the human's;
--   * INSPECTED and BACKTESTED are a research worker's to record, VALIDATED and above the owning role's (the core, after checking the
--     evidence — docs/strategy-platform/17 §1.3); an agent records DRAFT only;
--   * an event of the audit trail and a transition of an execution command can never be updated or deleted, by anyone — the code never
--     did (checked: no UPDATE or DELETE of either table in the repository), now the database says so too. TRUNCATE stays the owning role's
--     (the test fixture empties the tables between tests; nothing else does).

-- ---------------------------------------------------------------------------------------------------------------------------------
-- The job queue (ADR 0051 §4): imports, inspections, data imports, backtests, studies, reports. PostgreSQL is the queue — no broker.

CREATE TABLE IF NOT EXISTS research.job (
    job_id          text PRIMARY KEY,
    kind            text NOT NULL CHECK (kind ~ '^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+(:[a-z0-9_]+)?$'),
    payload         jsonb NOT NULL,
    status          text NOT NULL DEFAULT 'queued'
                    CHECK (status IN ('queued', 'leased', 'succeeded', 'failed', 'cancelled', 'dead')),
    priority        integer NOT NULL DEFAULT 100,
    idempotency_key text NOT NULL CHECK (length(btrim(idempotency_key)) > 0),
    principal_kind  text NOT NULL CHECK (principal_kind IN ('human', 'agent', 'system')),
    principal_id    text NOT NULL CHECK (length(btrim(principal_id)) > 0),
    parent_job_id   text REFERENCES research.job (job_id),
    attempts        integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    max_attempts    integer NOT NULL DEFAULT 3 CHECK (max_attempts >= 1),
    lease_owner     text,
    lease_until     timestamptz,
    not_before      timestamptz,
    progress        jsonb NOT NULL DEFAULT '{}',
    result          jsonb,
    error           jsonb,
    correlation_id  text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    started_at      timestamptz,
    finished_at     timestamptz,
    UNIQUE (kind, idempotency_key),
    CHECK ((status = 'leased') = (lease_owner IS NOT NULL AND lease_until IS NOT NULL)),
    CHECK (status NOT IN ('succeeded', 'failed', 'cancelled', 'dead') OR finished_at IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS job_ready  ON research.job (priority, created_at) WHERE status = 'queued';
CREATE INDEX IF NOT EXISTS job_leases ON research.job (lease_until) WHERE status = 'leased';
CREATE INDEX IF NOT EXISTS job_parent ON research.job (parent_job_id) WHERE parent_job_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS job_principal ON research.job (principal_kind, principal_id, created_at DESC);

CREATE OR REPLACE TRIGGER job_no_delete BEFORE DELETE ON research.job FOR EACH ROW EXECUTE FUNCTION research.refuse_delete();
CREATE OR REPLACE TRIGGER job_no_truncate BEFORE TRUNCATE ON research.job FOR EACH STATEMENT EXECUTE FUNCTION research.refuse_delete();

COMMENT ON TABLE research.job IS
    'Work queue of the platform (ADR 0051): claimed with FOR UPDATE SKIP LOCKED under a lease; at least once, effect once by idempotency key.';

-- ---------------------------------------------------------------------------------------------------------------------------------
-- A dataset is immutable (0007); whether it is still offered is a history of its own. Written by the owning role.

CREATE TABLE IF NOT EXISTS research.dataset_status (
    status_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_id  text NOT NULL REFERENCES research.dataset (dataset_id),
    status      text NOT NULL CHECK (status IN ('ARCHIVED', 'ACTIVE')),
    actor_kind  text NOT NULL CHECK (actor_kind IN ('human', 'agent', 'system')),
    actor       text NOT NULL,
    reason      text NOT NULL CHECK (length(btrim(reason)) > 0),
    recorded_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS dataset_status_by_dataset ON research.dataset_status (dataset_id, recorded_at DESC);

-- An experiment is immutable (0007); its conclusion is a row of its own. An agent's conclusion is always a proposal.

CREATE TABLE IF NOT EXISTS research.experiment_conclusion (
    conclusion_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    experiment_id text NOT NULL REFERENCES research.experiment (experiment_id),
    verdict       text NOT NULL CHECK (verdict IN ('supported', 'refuted', 'inconclusive')),
    text          text NOT NULL CHECK (length(btrim(text)) > 0),
    actor_kind    text NOT NULL CHECK (actor_kind IN ('human', 'agent', 'system')),
    actor         text NOT NULL,
    is_proposal   boolean NOT NULL DEFAULT false,
    recorded_at   timestamptz NOT NULL DEFAULT now(),
    CHECK (actor_kind <> 'agent' OR is_proposal)
);
CREATE INDEX IF NOT EXISTS experiment_conclusion_by_experiment ON research.experiment_conclusion (experiment_id, recorded_at DESC);

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['dataset_status', 'experiment_conclusion'] LOOP
        EXECUTE format('CREATE OR REPLACE TRIGGER %I BEFORE UPDATE OR DELETE ON research.%I FOR EACH ROW EXECUTE FUNCTION research.refuse_change()',
                       t || '_append_only', t);
        EXECUTE format('CREATE OR REPLACE TRIGGER %I BEFORE TRUNCATE ON research.%I FOR EACH STATEMENT EXECUTE FUNCTION research.refuse_change()',
                       t || '_no_truncate', t);
    END LOOP;
END
$$;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- Optuna's own tables (RDBStorage) live in a schema of their own, written by the research workers only (lot F2).

CREATE SCHEMA IF NOT EXISTS optuna;
COMMENT ON SCHEMA optuna IS 'Optuna RDBStorage tables (lot F2): written by research workers; referenced by research.optimization_study.';
REVOKE ALL ON SCHEMA optuna FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA optuna TO tradingos_research;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- Privileges of the new tables (0007 has no ALTER DEFAULT PRIVILEGES: every table says its own).

GRANT SELECT ON research.job, research.dataset_status, research.experiment_conclusion TO tradingos_research, tradingos_agent;
GRANT INSERT ON research.job TO tradingos_research, tradingos_agent;
GRANT UPDATE (status, attempts, lease_owner, lease_until, not_before, progress, result, error, started_at, finished_at)
    ON research.job TO tradingos_research;
GRANT INSERT ON research.experiment_conclusion TO tradingos_research, tradingos_agent;

ALTER TABLE research.job ENABLE ROW LEVEL SECURITY;
ALTER TABLE research.experiment_conclusion ENABLE ROW LEVEL SECURITY;

-- Workers see and drive every job. An agent sees and queues only its own (the core sets `tradingos.principal_id` with SET LOCAL in the
-- same transaction as the role), of the kinds open to agents — never a data import from MT5 — and below the human's priority (50).
DROP POLICY IF EXISTS research_read ON research.job;
DROP POLICY IF EXISTS research_insert ON research.job;
DROP POLICY IF EXISTS research_update ON research.job;
DROP POLICY IF EXISTS agent_read ON research.job;
DROP POLICY IF EXISTS agent_insert ON research.job;
CREATE POLICY research_read ON research.job FOR SELECT TO tradingos_research USING (true);
CREATE POLICY research_insert ON research.job FOR INSERT TO tradingos_research WITH CHECK (principal_kind IN ('agent', 'system'));
CREATE POLICY research_update ON research.job FOR UPDATE TO tradingos_research USING (true) WITH CHECK (true);
CREATE POLICY agent_read ON research.job FOR SELECT TO tradingos_agent
    USING (principal_kind = 'agent' AND principal_id = current_setting('tradingos.principal_id', true));
CREATE POLICY agent_insert ON research.job FOR INSERT TO tradingos_agent
    WITH CHECK (
        principal_kind = 'agent'
        AND principal_id = current_setting('tradingos.principal_id', true)
        AND priority >= 150
        AND kind IN ('strategy.import', 'strategy.inspect', 'backtest.run', 'study.run', 'robustness.run', 'report.render', 'data.import')
    );

DROP POLICY IF EXISTS read_all ON research.experiment_conclusion;
DROP POLICY IF EXISTS agent_insert ON research.experiment_conclusion;
DROP POLICY IF EXISTS research_insert ON research.experiment_conclusion;
CREATE POLICY read_all ON research.experiment_conclusion FOR SELECT TO tradingos_research, tradingos_agent USING (true);
CREATE POLICY agent_insert ON research.experiment_conclusion FOR INSERT TO tradingos_agent
    WITH CHECK (actor_kind = 'agent' AND is_proposal);
CREATE POLICY research_insert ON research.experiment_conclusion FOR INSERT TO tradingos_research
    WITH CHECK (actor_kind IN ('agent', 'system'));

-- ---------------------------------------------------------------------------------------------------------------------------------
-- Version statuses, narrowed (docs/strategy-platform/16 §4.1): a status above DRAFT is a claim that evidence exists. The research worker
-- records INSPECTED and BACKTESTED on evidence it produced; VALIDATED, APPROVED, DEPLOYED and RETIRED are the owning role's.

DROP POLICY IF EXISTS agent_insert ON research.strategy_version_status;
DROP POLICY IF EXISTS research_insert ON research.strategy_version_status;
CREATE POLICY agent_insert ON research.strategy_version_status FOR INSERT TO tradingos_agent
    WITH CHECK (actor_kind = 'agent' AND status = 'DRAFT');
CREATE POLICY research_insert ON research.strategy_version_status FOR INSERT TO tradingos_research
    WITH CHECK (actor_kind IN ('agent', 'system') AND status IN ('DRAFT', 'INSPECTED', 'BACKTESTED'));

-- ---------------------------------------------------------------------------------------------------------------------------------
-- The core's audit journals, append-only (docs/strategy-platform/19 §8).

CREATE OR REPLACE FUNCTION public.refuse_journal_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% is an append-only journal: % refused (record a new fact instead)', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'restrict_violation';
END
$$;

CREATE OR REPLACE TRIGGER events_append_only BEFORE UPDATE OR DELETE ON public.events
    FOR EACH ROW EXECUTE FUNCTION public.refuse_journal_change();
CREATE OR REPLACE TRIGGER command_transitions_append_only BEFORE UPDATE OR DELETE ON public.command_transitions
    FOR EACH ROW EXECUTE FUNCTION public.refuse_journal_change();
