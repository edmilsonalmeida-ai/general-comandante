-- P5 SUPERTEST L4 durable once-only authorization & full-cap reservation schema.
-- REVIEWED FILE FOR OWNER APPLICATION ONLY (database: general_lab, branch: br-floral-sound-bl5q0md3).
-- Do NOT reuse general_p2_once.permit, general_lab_p2_once, or GENERAL_LAB_P2_ONCE_PASSWORD.
-- Do NOT grant table privileges or owner credentials to general_lab_p5_once.

BEGIN;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'general_lab_p5_once') THEN
    CREATE ROLE general_lab_p5_once NOLOGIN CONNECTION LIMIT 1;
  END IF;
END
$$;

ALTER ROLE general_lab_p5_once NOLOGIN CONNECTION LIMIT 1;

CREATE SCHEMA IF NOT EXISTS general_p5_once AUTHORIZATION general_lab_owner;

REVOKE ALL ON SCHEMA general_p5_once FROM PUBLIC;
GRANT USAGE ON SCHEMA general_p5_once TO general_lab_p5_once;

CREATE TABLE IF NOT EXISTS general_p5_once.permit (
  singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
  permit_id text NOT NULL CHECK (permit_id ~ '^g26-p5-once-[a-f0-9]{64}$'),
  envelope_sha256 text NOT NULL CHECK (envelope_sha256 ~ '^[a-f0-9]{64}$'),
  owner_gate_sha256 text NOT NULL CHECK (owner_gate_sha256 ~ '^[a-f0-9]{64}$'),
  run_id text NOT NULL CHECK (run_id ~ '^[1-9][0-9]{0,19}$'),
  source_sha text NOT NULL CHECK (source_sha ~ '^[a-f0-9]{40}$'),
  plan_sha256 text NOT NULL CHECK (plan_sha256 ~ '^[a-f0-9]{64}$'),
  legacy_hold_micro bigint NOT NULL CHECK (legacy_hold_micro = 210000),
  prior_exposure_micro bigint NOT NULL CHECK (prior_exposure_micro >= 0),
  run_cap_micro bigint NOT NULL CHECK (run_cap_micro = 50000),
  aggregate_cap_micro bigint NOT NULL CHECK (aggregate_cap_micro = 2000000),
  expires_at timestamptz NOT NULL CHECK (expires_at <= '2026-12-31T04:59:00Z'::timestamptz),
  consumed_at timestamptz,
  CHECK (legacy_hold_micro + prior_exposure_micro + run_cap_micro <= aggregate_cap_micro)
);

CREATE TABLE IF NOT EXISTS general_p5_once.reservation (
  singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
  permit_id text NOT NULL UNIQUE CHECK (permit_id ~ '^g26-p5-once-[a-f0-9]{64}$'),
  envelope_sha256 text NOT NULL CHECK (envelope_sha256 ~ '^[a-f0-9]{64}$'),
  run_id text NOT NULL CHECK (run_id ~ '^[1-9][0-9]{0,19}$'),
  source_sha text NOT NULL CHECK (source_sha ~ '^[a-f0-9]{40}$'),
  plan_sha256 text NOT NULL CHECK (plan_sha256 ~ '^[a-f0-9]{64}$'),
  reserved_micro bigint NOT NULL CHECK (reserved_micro = 50000),
  legacy_hold_micro bigint NOT NULL CHECK (legacy_hold_micro = 210000),
  prior_exposure_micro bigint NOT NULL CHECK (prior_exposure_micro >= 0),
  aggregate_cap_micro bigint NOT NULL CHECK (aggregate_cap_micro = 2000000),
  status text NOT NULL CHECK (status IN ('RESERVED', 'SETTLED', 'UNCERTAIN_FROZEN')),
  actual_micro bigint CHECK (actual_micro IS NULL OR (actual_micro >= 0 AND actual_micro <= reserved_micro)),
  receipt_sha256 text CHECK (receipt_sha256 IS NULL OR receipt_sha256 ~ '^[a-f0-9]{64}$'),
  provider_calls integer NOT NULL DEFAULT 0 CHECK (provider_calls BETWEEN 0 AND 16),
  reserved_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  settled_at timestamptz,
  CHECK (legacy_hold_micro + prior_exposure_micro + reserved_micro <= aggregate_cap_micro),
  CHECK (
    (status = 'SETTLED' AND actual_micro IS NOT NULL AND receipt_sha256 IS NOT NULL AND settled_at IS NOT NULL)
    OR
    (status IN ('RESERVED', 'UNCERTAIN_FROZEN') AND actual_micro IS NULL AND settled_at IS NULL)
  )
);

ALTER TABLE general_p5_once.permit OWNER TO general_lab_owner;
ALTER TABLE general_p5_once.reservation OWNER TO general_lab_owner;

REVOKE ALL ON TABLE general_p5_once.permit FROM PUBLIC, general_lab_p5_once;
REVOKE ALL ON TABLE general_p5_once.reservation FROM PUBLIC, general_lab_p5_once;

CREATE OR REPLACE FUNCTION general_p5_once.admit_and_reserve(
  p_permit_id text,
  p_envelope_sha256 text,
  p_owner_gate_sha256 text,
  p_run_id text,
  p_source_sha text,
  p_plan_sha256 text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'pg_catalog', 'pg_temp'
SET lock_timeout TO '3s'
AS $function$
DECLARE
  perm general_p5_once.permit%ROWTYPE;
BEGIN
  IF session_user <> 'general_lab_p5_once' OR current_database() <> 'general_lab' THEN
    RAISE EXCEPTION 'P5_ONCE_SCOPE_DENIED';
  END IF;

  IF p_permit_id IS NULL OR p_permit_id !~ '^g26-p5-once-[a-f0-9]{64}$'
     OR p_envelope_sha256 IS NULL OR p_envelope_sha256 !~ '^[a-f0-9]{64}$'
     OR p_owner_gate_sha256 IS NULL OR p_owner_gate_sha256 !~ '^[a-f0-9]{64}$'
     OR p_run_id IS NULL OR p_run_id !~ '^[1-9][0-9]{0,19}$'
     OR p_source_sha IS NULL OR p_source_sha !~ '^[a-f0-9]{40}$'
     OR p_plan_sha256 IS NULL OR p_plan_sha256 !~ '^[a-f0-9]{64}$' THEN
    RAISE EXCEPTION 'P5_ONCE_PARAM_INVALID';
  END IF;

  -- Global one-shot guard: any existing reservation (RESERVED, UNCERTAIN_FROZEN, or SETTLED)
  -- permanently blocks another dispatch until independent owner reconciliation.
  IF EXISTS (SELECT 1 FROM general_p5_once.reservation WHERE singleton) THEN
    RAISE EXCEPTION 'P5_ONCE_ALREADY_RESERVED';
  END IF;

  UPDATE general_p5_once.permit
     SET consumed_at = clock_timestamp()
   WHERE singleton
     AND permit_id = p_permit_id
     AND envelope_sha256 = p_envelope_sha256
     AND owner_gate_sha256 = p_owner_gate_sha256
     AND run_id = p_run_id
     AND source_sha = p_source_sha
     AND plan_sha256 = p_plan_sha256
     AND consumed_at IS NULL
     AND expires_at > clock_timestamp()
   RETURNING * INTO perm;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'P5_ONCE_PERMIT_DENIED';
  END IF;

  IF perm.legacy_hold_micro <> 210000
     OR perm.run_cap_micro <> 50000
     OR perm.aggregate_cap_micro <> 2000000
     OR perm.legacy_hold_micro + perm.prior_exposure_micro + perm.run_cap_micro > perm.aggregate_cap_micro THEN
    RAISE EXCEPTION 'P5_ONCE_CAP_DENIED';
  END IF;

  INSERT INTO general_p5_once.reservation (
    singleton,
    permit_id,
    envelope_sha256,
    run_id,
    source_sha,
    plan_sha256,
    reserved_micro,
    legacy_hold_micro,
    prior_exposure_micro,
    aggregate_cap_micro,
    status
  ) VALUES (
    true,
    perm.permit_id,
    perm.envelope_sha256,
    perm.run_id,
    perm.source_sha,
    perm.plan_sha256,
    perm.run_cap_micro,
    perm.legacy_hold_micro,
    perm.prior_exposure_micro,
    perm.aggregate_cap_micro,
    'RESERVED'
  );

  -- Atomic with the reservation: revoke login immediately so no second run can authenticate.
  -- This already-authenticated session remains open for terminal settle_run / mark_uncertain.
  ALTER ROLE general_lab_p5_once NOLOGIN PASSWORD NULL;

  RETURN jsonb_build_object(
    'status', 'RESERVED',
    'permit_id', perm.permit_id,
    'reserved_micro', perm.run_cap_micro,
    'legacy_hold_micro', perm.legacy_hold_micro,
    'prior_exposure_micro', perm.prior_exposure_micro,
    'aggregate_cap_micro', perm.aggregate_cap_micro
  );
END
$function$;

CREATE OR REPLACE FUNCTION general_p5_once.settle_run(
  p_permit_id text,
  p_envelope_sha256 text,
  p_actual_micro bigint,
  p_provider_calls integer,
  p_receipt_sha256 text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'pg_catalog', 'pg_temp'
SET lock_timeout TO '3s'
AS $function$
DECLARE
  res general_p5_once.reservation%ROWTYPE;
BEGIN
  IF session_user <> 'general_lab_p5_once' OR current_database() <> 'general_lab' THEN
    RAISE EXCEPTION 'P5_ONCE_SCOPE_DENIED';
  END IF;

  IF p_permit_id IS NULL OR p_permit_id !~ '^g26-p5-once-[a-f0-9]{64}$'
     OR p_envelope_sha256 IS NULL OR p_envelope_sha256 !~ '^[a-f0-9]{64}$'
     OR p_actual_micro IS NULL OR p_actual_micro < 0 OR p_actual_micro > 50000
     OR p_provider_calls IS NULL OR p_provider_calls < 0 OR p_provider_calls > 16
     OR p_receipt_sha256 IS NULL OR p_receipt_sha256 !~ '^[a-f0-9]{64}$' THEN
    RAISE EXCEPTION 'P5_ONCE_PARAM_INVALID';
  END IF;

  UPDATE general_p5_once.reservation
     SET status = 'SETTLED',
         actual_micro = p_actual_micro,
         provider_calls = p_provider_calls,
         receipt_sha256 = p_receipt_sha256,
         settled_at = clock_timestamp()
   WHERE singleton
     AND permit_id = p_permit_id
     AND envelope_sha256 = p_envelope_sha256
     AND status = 'RESERVED'
     AND p_actual_micro <= reserved_micro
   RETURNING * INTO res;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'P5_ONCE_SETTLE_DENIED';
  END IF;

  RETURN jsonb_build_object(
    'status', res.status,
    'permit_id', res.permit_id,
    'reserved_micro', res.reserved_micro,
    'actual_micro', res.actual_micro,
    'unused_micro', res.reserved_micro - res.actual_micro,
    'provider_calls', res.provider_calls,
    'receipt_sha256', res.receipt_sha256
  );
END
$function$;

CREATE OR REPLACE FUNCTION general_p5_once.mark_uncertain(
  p_permit_id text,
  p_envelope_sha256 text,
  p_provider_calls integer
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'pg_catalog', 'pg_temp'
SET lock_timeout TO '3s'
AS $function$
DECLARE
  res general_p5_once.reservation%ROWTYPE;
BEGIN
  IF session_user <> 'general_lab_p5_once' OR current_database() <> 'general_lab' THEN
    RAISE EXCEPTION 'P5_ONCE_SCOPE_DENIED';
  END IF;

  IF p_permit_id IS NULL OR p_permit_id !~ '^g26-p5-once-[a-f0-9]{64}$'
     OR p_envelope_sha256 IS NULL OR p_envelope_sha256 !~ '^[a-f0-9]{64}$'
     OR p_provider_calls IS NULL OR p_provider_calls < 0 OR p_provider_calls > 16 THEN
    RAISE EXCEPTION 'P5_ONCE_PARAM_INVALID';
  END IF;

  -- Preserves full 50,000 micro-USD reservation untouched until independent owner reconciliation.
  UPDATE general_p5_once.reservation
     SET status = 'UNCERTAIN_FROZEN',
         provider_calls = GREATEST(provider_calls, p_provider_calls)
   WHERE singleton
     AND permit_id = p_permit_id
     AND envelope_sha256 = p_envelope_sha256
     AND status = 'RESERVED'
   RETURNING * INTO res;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'P5_ONCE_UNCERTAIN_DENIED';
  END IF;

  RETURN jsonb_build_object(
    'status', res.status,
    'permit_id', res.permit_id,
    'reserved_micro', res.reserved_micro,
    'provider_calls', res.provider_calls
  );
END
$function$;

ALTER FUNCTION general_p5_once.admit_and_reserve(text, text, text, text, text, text) OWNER TO general_lab_owner;
ALTER FUNCTION general_p5_once.settle_run(text, text, bigint, integer, text) OWNER TO general_lab_owner;
ALTER FUNCTION general_p5_once.mark_uncertain(text, text, integer) OWNER TO general_lab_owner;

REVOKE ALL ON FUNCTION general_p5_once.admit_and_reserve(text, text, text, text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION general_p5_once.settle_run(text, text, bigint, integer, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION general_p5_once.mark_uncertain(text, text, integer) FROM PUBLIC;

GRANT EXECUTE ON FUNCTION general_p5_once.admit_and_reserve(text, text, text, text, text, text) TO general_lab_p5_once;
GRANT EXECUTE ON FUNCTION general_p5_once.settle_run(text, text, bigint, integer, text) TO general_lab_p5_once;
GRANT EXECUTE ON FUNCTION general_p5_once.mark_uncertain(text, text, integer) TO general_lab_p5_once;

COMMIT;

-- ============================================================================
-- OWNER RUN-TIME PERMIT TEMPLATE (execute only after merging PR #195, creating
-- the lab secrets, and dispatching the single workflow run waiting on 'lab'):
--
-- 1. Compute permit_id, envelope_sha256, owner_gate_sha256, plan_sha256 locally
--    using p5_authority.build_authorization_envelope(...) with the exact run_id,
--    main commit SHA, prior_exposure_micro, and SHA-256 of the two API keys.
-- 2. Insert the single permit row (replace placeholders):
--    INSERT INTO general_p5_once.permit (
--      singleton, permit_id, envelope_sha256, owner_gate_sha256,
--      run_id, source_sha, plan_sha256,
--      legacy_hold_micro, prior_exposure_micro, run_cap_micro, aggregate_cap_micro,
--      expires_at, consumed_at
--    ) VALUES (
--      true, '<permit_id>', '<envelope_sha256>', '<owner_gate_sha256>',
--      '<run_id>', '<main_sha>', '<plan_sha256>',
--      210000, 0, 50000, 2000000,
--      '2026-12-31T04:59:00Z'::timestamptz, NULL
--    );
-- 3. Enable a short login window and store password in lab secret
--    GENERAL_LAB_P5_ONCE_PASSWORD:
--    ALTER ROLE general_lab_p5_once LOGIN PASSWORD '<fresh-secret>'
--      VALID UNTIL '<now + 10 min UTC>';
-- 4. Approve the 'lab' environment gate ONCE. admit_and_reserve() revokes
--    LOGIN atomically upon reserving 50,000 micro-USD.
-- ============================================================================
