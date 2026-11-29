-- 0009 governance — lot C6 (ADR 0052; design: docs/strategy-platform/16 §4.1, 19 §2 to §4).
--
-- Additive: a `governance` schema with the principals, their capability tokens (hashed), the owner's passphrase (hashed with scrypt),
-- the human gestures and their single use. Exhorte decided on 2026-11-28 that the strengthened gesture is the passphrase alone.
--
-- WHAT THE DATABASE ENFORCES HERE:
--   * neither privilege role of 0007 reaches this schema at all — not even to read: a token, a gesture or a hash is never theirs;
--   * a token given to an agent can never carry a capability of the agents' deny list (the same list as governance/capabilities.py; a test
--     compares the two), checked at insert;
--   * a token is never edited: it is revoked, once, and nothing else of it ever changes; a principal's identity and kind never change;
--   * a gesture and its use are history: never updated, never deleted; a gesture is used at most once (the primary key of gesture_use).
-- TRUNCATE stays the owning role's (the test fixture empties these tables between tests; nothing else does).

CREATE SCHEMA IF NOT EXISTS governance;
COMMENT ON SCHEMA governance IS 'Principals, capability tokens, the owner passphrase, human gestures (ADR 0052). Owner only.';
REVOKE ALL ON SCHEMA governance FROM PUBLIC;
REVOKE ALL ON SCHEMA governance FROM tradingos_research, tradingos_agent;

CREATE TABLE IF NOT EXISTS governance.principal (
    principal_id text PRIMARY KEY CHECK (principal_id ~ '^(human|agent|service):[A-Za-z0-9_.:-]{1,64}$'),
    kind         text NOT NULL CHECK (kind IN ('human', 'agent', 'service')),
    display_name text NOT NULL DEFAULT '',
    created_at   timestamptz NOT NULL DEFAULT now(),
    disabled_at  timestamptz,
    CHECK (split_part(principal_id, ':', 1) = kind)
);

CREATE TABLE IF NOT EXISTS governance.capability_token (
    token_id          text PRIMARY KEY,
    principal_id      text NOT NULL REFERENCES governance.principal (principal_id),
    token_sha256      text NOT NULL UNIQUE CHECK (token_sha256 ~ '^[0-9a-f]{64}$'),
    capabilities      text[] NOT NULL CHECK (cardinality(capabilities) > 0),
    issued_at         timestamptz NOT NULL DEFAULT now(),
    expires_at        timestamptz NOT NULL,
    issued_by         text NOT NULL CHECK (length(btrim(issued_by)) > 0),
    issued_gesture_id text,
    revoked_at        timestamptz,
    revoked_by        text,
    revoked_reason    text,
    CHECK (expires_at > issued_at),
    CHECK ((revoked_at IS NULL) = (revoked_by IS NULL))
);
CREATE INDEX IF NOT EXISTS capability_token_by_principal ON governance.capability_token (principal_id, issued_at DESC);

CREATE TABLE IF NOT EXISTS governance.owner_secret (
    principal_id    text PRIMARY KEY REFERENCES governance.principal (principal_id),
    passphrase_hash text NOT NULL CHECK (passphrase_hash LIKE 'scrypt$%'),
    updated_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS governance.human_gesture (
    gesture_id     text PRIMARY KEY,
    principal_id   text NOT NULL REFERENCES governance.principal (principal_id),
    op             text NOT NULL CHECK (length(btrim(op)) > 0),
    target         text NOT NULL CHECK (length(btrim(target)) > 0),
    payload_sha256 text NOT NULL CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
    method         text NOT NULL DEFAULT 'passphrase' CHECK (method = 'passphrase'),
    outcome        text NOT NULL CHECK (outcome IN ('verified', 'refused')),
    reason         text,
    issued_at      timestamptz NOT NULL DEFAULT now(),
    expires_at     timestamptz NOT NULL,
    CHECK (expires_at >= issued_at)
);
CREATE INDEX IF NOT EXISTS human_gesture_refusals ON governance.human_gesture (principal_id, issued_at DESC) WHERE outcome = 'refused';

CREATE TABLE IF NOT EXISTS governance.gesture_use (
    gesture_id text PRIMARY KEY REFERENCES governance.human_gesture (gesture_id),
    used_at    timestamptz NOT NULL DEFAULT now(),
    used_by_op text NOT NULL
);

-- ---------------------------------------------------------------------------------------------------------------------------------
-- The agents' deny list (ADR 0052 §3), held here as well as in governance/capabilities.py. Prefixes close whole families.

CREATE OR REPLACE FUNCTION governance.agent_denied_capabilities() RETURNS text[] LANGUAGE sql IMMUTABLE AS $$
    SELECT ARRAY['strategy:approve', 'strategy:retire', 'strategy:license:declare', 'data:partition:declare', 'research:final_test',
                 'deploy:broker:operate', 'agents:manage']::text[]
$$;

CREATE OR REPLACE FUNCTION governance.agent_denied_prefixes() RETURNS text[] LANGUAGE sql IMMUTABLE AS $$
    SELECT ARRAY['authorize:', 'finance:', 'governance:']::text[]
$$;

CREATE OR REPLACE FUNCTION governance.refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'governance.% is history: % refused', TG_TABLE_NAME, TG_OP USING ERRCODE = 'restrict_violation';
END
$$;

CREATE OR REPLACE FUNCTION governance.check_capability_token() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    holder text;
BEGIN
    IF TG_OP = 'INSERT' THEN
        SELECT kind INTO holder FROM governance.principal WHERE principal_id = NEW.principal_id;
        IF holder = 'agent' AND (
            NEW.capabilities && governance.agent_denied_capabilities()
            OR EXISTS (SELECT 1 FROM unnest(NEW.capabilities) c, unnest(governance.agent_denied_prefixes()) p WHERE c LIKE p || '%')
        ) THEN
            RAISE EXCEPTION 'an agent''s token can never carry a capability of the deny list (ADR 0052 §3): %', NEW.capabilities
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    -- UPDATE: a token is revoked, once, and nothing else of it ever changes.
    IF OLD.revoked_at IS NOT NULL
       OR NEW.revoked_at IS NULL
       OR (NEW.token_id, NEW.principal_id, NEW.token_sha256, NEW.capabilities, NEW.issued_at, NEW.expires_at, NEW.issued_by,
           NEW.issued_gesture_id) IS DISTINCT FROM
          (OLD.token_id, OLD.principal_id, OLD.token_sha256, OLD.capabilities, OLD.issued_at, OLD.expires_at, OLD.issued_by,
           OLD.issued_gesture_id) THEN
        RAISE EXCEPTION 'a capability token is never edited: it is revoked, once' USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END
$$;

CREATE OR REPLACE FUNCTION governance.check_principal() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.principal_id IS DISTINCT FROM OLD.principal_id OR NEW.kind IS DISTINCT FROM OLD.kind
       OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
        RAISE EXCEPTION 'a principal''s identity and kind never change' USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END
$$;

CREATE OR REPLACE TRIGGER capability_token_guard BEFORE INSERT OR UPDATE ON governance.capability_token
    FOR EACH ROW EXECUTE FUNCTION governance.check_capability_token();
CREATE OR REPLACE TRIGGER capability_token_no_delete BEFORE DELETE ON governance.capability_token
    FOR EACH ROW EXECUTE FUNCTION governance.refuse_change();
CREATE OR REPLACE TRIGGER principal_guard BEFORE UPDATE ON governance.principal
    FOR EACH ROW EXECUTE FUNCTION governance.check_principal();
CREATE OR REPLACE TRIGGER principal_no_delete BEFORE DELETE ON governance.principal
    FOR EACH ROW EXECUTE FUNCTION governance.refuse_change();
CREATE OR REPLACE TRIGGER human_gesture_append_only BEFORE UPDATE OR DELETE ON governance.human_gesture
    FOR EACH ROW EXECUTE FUNCTION governance.refuse_change();
CREATE OR REPLACE TRIGGER gesture_use_append_only BEFORE UPDATE OR DELETE ON governance.gesture_use
    FOR EACH ROW EXECUTE FUNCTION governance.refuse_change();

COMMENT ON TABLE governance.capability_token IS 'A token is a random 256-bit secret: only its SHA-256 is kept. Revoked once, never edited.';
COMMENT ON TABLE governance.owner_secret IS 'The owner passphrase, hashed with scrypt (parameters in the hash). Never written to .env.';
COMMENT ON TABLE governance.gesture_use IS 'One row per used gesture: the primary key makes a gesture single-use.';
