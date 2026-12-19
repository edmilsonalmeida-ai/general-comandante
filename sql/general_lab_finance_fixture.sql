-- Only synthetic amounts, never a live provider ledger.
BEGIN;
DO $guard$ BEGIN
 IF current_database() <> 'general_lab' THEN RAISE EXCEPTION 'GENERAL_LAB_ONLY'; END IF;
END $guard$;

CREATE SCHEMA IF NOT EXISTS general_finance_fixture;

REVOKE ALL ON SCHEMA general_finance_fixture FROM PUBLIC;

CREATE TABLE IF NOT EXISTS general_finance_fixture.budget (
 scope text PRIMARY KEY CHECK (scope = 'LAB_SYNTHETIC'),
 cap_micro bigint NOT NULL CHECK (cap_micro = 2000000)
);

ALTER TABLE general_finance_fixture.budget ADD COLUMN IF NOT EXISTS revision bigint NOT NULL DEFAULT 0;

INSERT INTO general_finance_fixture.budget(scope,cap_micro) VALUES ('LAB_SYNTHETIC',2000000) ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS general_finance_fixture.reservation (
 scope text NOT NULL REFERENCES general_finance_fixture.budget(scope),
 request_id text NOT NULL CHECK (request_id ~ '^fixture-[a-z0-9-]{1,70}$'),
 ceiling_micro bigint NOT NULL CHECK (ceiling_micro BETWEEN 1 AND 2000000),
 status text NOT NULL DEFAULT 'RESERVED' CHECK (status IN ('RESERVED','UNCERTAIN','SETTLED')),
 actual_micro bigint,
 synthetic_receipt text UNIQUE CHECK (synthetic_receipt ~ '^fixture-[a-z0-9-]{1,70}$'),
 created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
 PRIMARY KEY(scope,request_id),
 CHECK((status='SETTLED' AND actual_micro IS NOT NULL AND actual_micro BETWEEN 0 AND ceiling_micro AND synthetic_receipt IS NOT NULL)
    OR (status <> 'SETTLED' AND actual_micro IS NULL AND synthetic_receipt IS NULL))
);

CREATE OR REPLACE FUNCTION general_finance_fixture.reserve(p_id text, p_ceiling bigint)
RETURNS text
LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog AS $fn$
DECLARE
 cap bigint;
 committed_total numeric;
 old general_finance_fixture.reservation%ROWTYPE;
BEGIN
 IF p_id IS NULL OR p_id !~ '^fixture-[a-z0-9-]{1,70}$'
    OR p_ceiling IS NULL OR p_ceiling NOT BETWEEN 1 AND 2000000
 THEN RAISE EXCEPTION 'INVALID_FIXTURE_REQUEST'; END IF;
 UPDATE general_finance_fixture.budget b SET revision=b.revision+1
   WHERE b.scope='LAB_SYNTHETIC' RETURNING b.cap_micro INTO STRICT cap;
 SELECT * INTO old FROM general_finance_fixture.reservation
   WHERE scope='LAB_SYNTHETIC' AND request_id=p_id;
 IF FOUND THEN
   IF old.ceiling_micro<>p_ceiling THEN RAISE EXCEPTION 'IDEMPOTENCY_CONFLICT'; END IF;
   IF old.status='UNCERTAIN' THEN RETURN 'RECONCILE_NO_RETRY'; END IF;
   RETURN 'REUSE_'||old.status;
 END IF;
 SELECT COALESCE(sum(CASE WHEN status='SETTLED' THEN actual_micro ELSE ceiling_micro END),0)
   INTO committed_total FROM general_finance_fixture.reservation WHERE scope='LAB_SYNTHETIC';
 IF committed_total+p_ceiling>cap THEN RETURN 'CAP_BLOCKED'; END IF;
 INSERT INTO general_finance_fixture.reservation(scope,request_id,ceiling_micro)
   VALUES ('LAB_SYNTHETIC',p_id,p_ceiling);
 RETURN 'RESERVED_NEW';
END $fn$;

CREATE OR REPLACE FUNCTION general_finance_fixture.mark_uncertain(p_id text)
RETURNS text
LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog AS $fn$
DECLARE old text;
BEGIN
 UPDATE general_finance_fixture.budget SET revision=revision+1 WHERE scope='LAB_SYNTHETIC';
 SELECT status INTO STRICT old FROM general_finance_fixture.reservation
   WHERE scope='LAB_SYNTHETIC' AND request_id=p_id;
 IF old='SETTLED' THEN RETURN 'ALREADY_SETTLED'; END IF;
 UPDATE general_finance_fixture.reservation SET status='UNCERTAIN' WHERE scope='LAB_SYNTHETIC' AND request_id=p_id;
 RETURN 'RECONCILE_NO_RETRY';
END $fn$;

CREATE OR REPLACE FUNCTION general_finance_fixture.settle_fixture(p_id text, p_actual bigint, p_receipt text)
RETURNS text
LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog AS $fn$
DECLARE old general_finance_fixture.reservation%ROWTYPE;
BEGIN
 IF p_receipt IS NULL OR p_receipt !~ '^fixture-[a-z0-9-]{1,70}$' OR p_actual IS NULL OR p_actual < 0
   THEN RAISE EXCEPTION 'INVALID_FIXTURE_RECEIPT'; END IF;
 UPDATE general_finance_fixture.budget SET revision=revision+1 WHERE scope='LAB_SYNTHETIC';
 SELECT * INTO STRICT old FROM general_finance_fixture.reservation WHERE scope='LAB_SYNTHETIC' AND request_id=p_id;
 IF old.status='SETTLED' THEN
   IF old.actual_micro<>p_actual OR old.synthetic_receipt<>p_receipt THEN RAISE EXCEPTION 'RECEIPT_CONFLICT'; END IF;
   RETURN 'REUSE_SETTLED';
 END IF;
 IF p_actual>old.ceiling_micro THEN RAISE EXCEPTION 'COST_ABOVE_RESERVE'; END IF;
 UPDATE general_finance_fixture.reservation
 SET status='SETTLED',actual_micro=p_actual,synthetic_receipt=p_receipt
 WHERE scope='LAB_SYNTHETIC' AND request_id=p_id;
 RETURN 'SETTLED_NEW';
END $fn$;

REVOKE ALL ON ALL TABLES IN SCHEMA general_finance_fixture FROM PUBLIC;

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA general_finance_fixture FROM PUBLIC;
COMMIT;
