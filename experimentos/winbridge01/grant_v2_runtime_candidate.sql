-- LAB candidate ONLY. Do NOT apply without explicit titular authorization and
-- prior independent review. Never applied automatically by tests or CI.
--
-- Purpose: define the minimal runtime readback role for Neon LAB (general_lab)
-- without SUPERUSER, without reusing any NOLOGIN role or credential (#26 8175320725),
-- and without violating the V2 _owner_only invariant (writes remain exclusive to
-- general_lab_owner; runtime reader gets SELECT-only on V2 objects + minimal
-- columns of general_lab_queue.job).
--
-- Credential custody: NO password is embedded in this SQL. After role creation,
-- the titular sets the password out-of-band in Neon Console / psql under their
-- own custody (GitHub Environment 'lab' secret or Windows DPAPI, never in git/chat).

BEGIN;
DO $$ BEGIN
    IF current_database() <> 'general_lab' THEN
        RAISE EXCEPTION 'GENERAL_LAB_DATABASE_REQUIRED';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'general_lab_queue') THEN
        RAISE EXCEPTION 'GENERAL_LAB_QUEUE_SCHEMA_REQUIRED';
    END IF;
END $$;

-- 1. Create dedicated LOGIN role (never reuse NOLOGIN roles; no SUPERUSER/INHERIT/CREATEROLE).
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'general_lab_v2_reader') THEN
        CREATE ROLE general_lab_v2_reader
            LOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT
            NOREPLICATION
            NOBYPASSRLS;
    ELSE
        -- Fail closed if an existing role is NOLOGIN or privileged.
        IF EXISTS (
            SELECT 1 FROM pg_roles
            WHERE rolname = 'general_lab_v2_reader'
              AND (NOT rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole
                   OR rolinherit OR rolreplication OR rolbypassrls)
        ) THEN
            RAISE EXCEPTION 'INCOMPATIBLE_RUNTIME_ROLE_ATTRIBUTES';
        END IF;
    END IF;
END $$;

-- 2. Defense-in-depth session defaults: strictly read-only, safe search_path, short timeouts.
ALTER ROLE general_lab_v2_reader SET default_transaction_read_only = on;
ALTER ROLE general_lab_v2_reader SET search_path = pg_catalog, pg_temp;
ALTER ROLE general_lab_v2_reader SET statement_timeout = '5s';
ALTER ROLE general_lab_v2_reader SET lock_timeout = '3s';

-- 3. Strip any default public privileges and grant minimal database/schema access.
REVOKE ALL ON DATABASE general_lab FROM general_lab_v2_reader;
REVOKE ALL ON SCHEMA public FROM general_lab_v2_reader;
REVOKE ALL ON SCHEMA general_lab_queue FROM general_lab_v2_reader;
REVOKE ALL ON ALL TABLES IN SCHEMA general_lab_queue FROM general_lab_v2_reader;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA general_lab_queue FROM general_lab_v2_reader;

GRANT CONNECT ON DATABASE general_lab TO general_lab_v2_reader;
GRANT USAGE ON SCHEMA general_lab_queue TO general_lab_v2_reader;

-- 4. Minimal SELECT-only grants on the four V2 tables.
-- No INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER or EXECUTE grants.
GRANT SELECT ON
    general_lab_queue.executor_pin_v2,
    general_lab_queue.lease_v2,
    general_lab_queue.receipt_v2,
    general_lab_queue.handoff_evidence_v2
TO general_lab_v2_reader;

-- 5. Minimal column-level SELECT on general_lab_queue.job for readback confirmation.
GRANT SELECT (
    id,
    request_digest,
    operation,
    state,
    worker,
    fence,
    receipt_digest,
    lease_until
) ON general_lab_queue.job TO general_lab_v2_reader;

COMMIT;
