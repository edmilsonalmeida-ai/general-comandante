-- P5 SUPERTEST L4 durable once-only authorization & full-cap reservation schema.
-- REVIEWED FILE FOR OWNER APPLICATION ONLY (database: general_lab, branch: br-floral-sound-bl5q0md3).
-- Do NOT reuse general_p2_once.permit, general_lab_p2_once, or GENERAL_LAB_P2_ONCE_PASSWORD.
-- Do NOT grant table privileges or owner credentials to general_lab_p5_once.
--
-- Reservation invariant: the full 50,000 micro-USD reservation (reserved_micro = 50000) is kept
-- INTACT from admission until the owner's independent receipt audit. No function executable by
-- general_lab_p5_once releases, reduces or decrements reserved_micro, and no runner-reachable
-- status implies the funds are free:
--   RESERVED -> SETTLED_PENDING_AUDIT (runner records observed evidence only)
--   RESERVED -> UNCERTAIN_FROZEN      (runner stop; full reservation kept)
--   SETTLED_PENDING_AUDIT | UNCERTAIN_FROZEN -> CLOSED_AFTER_AUDIT
--        (owner-only owner_close_after_audit, after independent audit; never a new dispatch)
-- A crash at any point after admission leaves the row in place with reserved_micro = 50000 and
-- blocks any new dispatch (admit_and_reserve refuses whenever a reservation row exists).
--
-- Strictly fresh creation: no IF NOT EXISTS / OR REPLACE. If general_lab_p5_once or
-- general_p5_once already exists, this script fails and rolls back; investigate instead.

BEGIN;

-- Preflight: refuse if any P5 object or role already exists.
DO $preflight$
BEGIN
  IF pg_catalog.to_regrole('general_lab_p5_once') IS NOT NULL THEN
    RAISE EXCEPTION 'P5_ONCE_ROLE_ALREADY_EXISTS';
  END IF;
  IF EXISTS (SELECT 1 FROM pg_catalog.pg_namespace WHERE nspname = 'general_p5_once') THEN
    RAISE EXCEPTION 'P5_ONCE_SCHEMA_ALREADY_EXISTS';
  END IF;
  IF pg_catalog.to_regrole('general_lab_owner') IS NULL THEN
    RAISE EXCEPTION 'P5_ONCE_OWNER_ROLE_MISSING';
  END IF;
END
$preflight$;

CREATE ROLE general_lab_p5_once NOLOGIN CONNECTION LIMIT 1;

CREATE SCHEMA general_p5_once AUTHORIZATION general_lab_owner;

REVOKE ALL ON SCHEMA general_p5_once FROM PUBLIC;
GRANT USAGE ON SCHEMA general_p5_once TO general_lab_p5_once;

CREATE TABLE general_p5_once.permit (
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

CREATE TABLE general_p5_once.reservation (
  singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
  permit_id text NOT NULL UNIQUE CHECK (permit_id ~ '^g26-p5-once-[a-f0-9]{64}$'),
  envelope_sha256 text NOT NULL CHECK (envelope_sha256 ~ '^[a-f0-9]{64}$'),
  run_id text NOT NULL CHECK (run_id ~ '^[1-9][0-9]{0,19}$'),
  source_sha text NOT NULL CHECK (source_sha ~ '^[a-f0-9]{40}$'),
  plan_sha256 text NOT NULL CHECK (plan_sha256 ~ '^[a-f0-9]{64}$'),
  -- Never changed after admission by any function in this file.
  reserved_micro bigint NOT NULL CHECK (reserved_micro = 50000),
  legacy_hold_micro bigint NOT NULL CHECK (legacy_hold_micro = 210000),
  prior_exposure_micro bigint NOT NULL CHECK (prior_exposure_micro >= 0),
  aggregate_cap_micro bigint NOT NULL CHECK (aggregate_cap_micro = 2000000),
  status text NOT NULL CHECK (status IN (
    'RESERVED', 'SETTLED_PENDING_AUDIT', 'UNCERTAIN_FROZEN', 'CLOSED_AFTER_AUDIT'
  )),
  -- Admission session fence: only the session holding the fence token returned by
-- admission (plus the same backend pid) may record evidence.
  admission_backend_pid integer NOT NULL,
  -- SHA-256 of a random fence token returned only to the admitting session.
  admission_fence_sha256 text NOT NULL CHECK (admission_fence_sha256 ~ '^[a-f0-9]{64}$'),
  -- Observations recorded by the runner; never a release.
  observed_actual_micro bigint CHECK (
    observed_actual_micro IS NULL OR (observed_actual_micro >= 0 AND observed_actual_micro <= reserved_micro)
  ),
  observed_unused_micro_pending_audit bigint CHECK (
    observed_unused_micro_pending_audit IS NULL
    OR observed_unused_micro_pending_audit = reserved_micro - observed_actual_micro
  ),
  receipt_sha256 text CHECK (receipt_sha256 IS NULL OR receipt_sha256 ~ '^[a-f0-9]{64}$'),
  evidence_canonical text CHECK (evidence_canonical IS NULL OR pg_catalog.octet_length(evidence_canonical) <= 65536),
  evidence_sha256 text CHECK (evidence_sha256 IS NULL OR evidence_sha256 ~ '^[a-f0-9]{64}$'),
  provider_calls integer NOT NULL DEFAULT 0 CHECK (provider_calls BETWEEN 0 AND 21),
  reserved_at timestamptz NOT NULL DEFAULT pg_catalog.clock_timestamp(),
  recorded_at timestamptz,
  frozen_at timestamptz,
  -- Owner-only post-audit close.
  audit_ref text CHECK (audit_ref IS NULL OR audit_ref ~ '^[A-Za-z0-9:/._#-]{8,200}$'),
  audited_actual_micro bigint CHECK (
    audited_actual_micro IS NULL OR (audited_actual_micro >= 0 AND audited_actual_micro <= reserved_micro)
  ),
  closed_at timestamptz,
  CHECK (legacy_hold_micro + prior_exposure_micro + reserved_micro <= aggregate_cap_micro),
  CHECK (
    (evidence_canonical IS NULL AND evidence_sha256 IS NULL)
    OR (evidence_canonical IS NOT NULL AND evidence_sha256 IS NOT NULL)
  ),
  CHECK (
    (
      status IN ('RESERVED', 'UNCERTAIN_FROZEN')
      AND observed_actual_micro IS NULL
      AND observed_unused_micro_pending_audit IS NULL
      AND receipt_sha256 IS NULL
      AND recorded_at IS NULL
    )
    OR (
      status = 'SETTLED_PENDING_AUDIT'
      AND observed_actual_micro IS NOT NULL
      AND observed_unused_micro_pending_audit IS NOT NULL
      AND receipt_sha256 IS NOT NULL
      AND evidence_canonical IS NOT NULL
      AND recorded_at IS NOT NULL
    )
    OR (status = 'CLOSED_AFTER_AUDIT')
  ),
  CHECK (
    (status = 'CLOSED_AFTER_AUDIT' AND audit_ref IS NOT NULL AND audited_actual_micro IS NOT NULL AND closed_at IS NOT NULL)
    OR (status <> 'CLOSED_AFTER_AUDIT' AND audit_ref IS NULL AND audited_actual_micro IS NULL AND closed_at IS NULL)
  )
);

-- Sanitized per-call evidence, persisted durably right after each settled call so that a crash
-- before the final receipt still leaves auditable evidence. Private to the owner.
CREATE TABLE general_p5_once.call_evidence (
  step_index integer PRIMARY KEY CHECK (step_index BETWEEN 0 AND 20),
  permit_id text NOT NULL CHECK (permit_id ~ '^g26-p5-once-[a-f0-9]{64}$'),
  evidence_canonical text NOT NULL CHECK (pg_catalog.octet_length(evidence_canonical) BETWEEN 2 AND 8192),
  evidence_sha256 text NOT NULL CHECK (evidence_sha256 ~ '^[a-f0-9]{64}$'),
  recorded_at timestamptz NOT NULL DEFAULT pg_catalog.clock_timestamp()
);

ALTER TABLE general_p5_once.permit OWNER TO general_lab_owner;
ALTER TABLE general_p5_once.reservation OWNER TO general_lab_owner;
ALTER TABLE general_p5_once.call_evidence OWNER TO general_lab_owner;

REVOKE ALL ON TABLE general_p5_once.permit FROM PUBLIC, general_lab_p5_once;
REVOKE ALL ON TABLE general_p5_once.reservation FROM PUBLIC, general_lab_p5_once;
REVOKE ALL ON TABLE general_p5_once.call_evidence FROM PUBLIC, general_lab_p5_once;

CREATE FUNCTION general_p5_once.admit_and_reserve(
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
SET search_path = pg_catalog, pg_temp
SET lock_timeout = '3s'
AS $function$
DECLARE
  perm general_p5_once.permit%ROWTYPE;
  v_fence text;
BEGIN
  IF session_user <> 'general_lab_p5_once' OR pg_catalog.current_database() <> 'general_lab' THEN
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

  -- Global one-shot guard: any existing reservation (RESERVED, SETTLED_PENDING_AUDIT,
  -- UNCERTAIN_FROZEN, or CLOSED_AFTER_AUDIT) permanently blocks another dispatch.
  IF EXISTS (SELECT 1 FROM general_p5_once.reservation WHERE singleton) THEN
    RAISE EXCEPTION 'P5_ONCE_ALREADY_RESERVED';
  END IF;

  UPDATE general_p5_once.permit
     SET consumed_at = pg_catalog.clock_timestamp()
   WHERE singleton
     AND permit_id = p_permit_id
     AND envelope_sha256 = p_envelope_sha256
     AND owner_gate_sha256 = p_owner_gate_sha256
     AND run_id = p_run_id
     AND source_sha = p_source_sha
     AND plan_sha256 = p_plan_sha256
     AND consumed_at IS NULL
     AND expires_at > pg_catalog.clock_timestamp()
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

  -- Session fence token: known only to this admitting session (kept in runner memory).
  v_fence := pg_catalog.replace(pg_catalog.gen_random_uuid()::text || pg_catalog.gen_random_uuid()::text, '-', '');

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
    status,
    admission_backend_pid,
    admission_fence_sha256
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
    'RESERVED',
    pg_catalog.pg_backend_pid(),
    pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(v_fence, 'UTF8')), 'hex')
  );

  -- Atomic with the reservation: revoke login immediately so no second run can authenticate.
  -- This already-authenticated session remains open to record evidence only.
  ALTER ROLE general_lab_p5_once NOLOGIN PASSWORD NULL;

  RETURN pg_catalog.jsonb_build_object(
    'status', 'RESERVED',
    'permit_id', perm.permit_id,
    'reserved_micro', perm.run_cap_micro,
    'legacy_hold_micro', perm.legacy_hold_micro,
    'prior_exposure_micro', perm.prior_exposure_micro,
    'aggregate_cap_micro', perm.aggregate_cap_micro,
    'session_fence', v_fence
  );
END
$function$;

-- Persist one sanitized per-call evidence record. Never touches reserved_micro or status.
CREATE FUNCTION general_p5_once.record_call_evidence(
  p_permit_id text,
  p_envelope_sha256 text,
  p_session_fence text,
  p_step_index integer,
  p_evidence_canonical text,
  p_evidence_sha256 text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
SET lock_timeout = '3s'
AS $function$
DECLARE
  res general_p5_once.reservation%ROWTYPE;
  v_next integer;
BEGIN
  IF session_user <> 'general_lab_p5_once' OR pg_catalog.current_database() <> 'general_lab' THEN
    RAISE EXCEPTION 'P5_ONCE_SCOPE_DENIED';
  END IF;

  IF p_permit_id IS NULL OR p_permit_id !~ '^g26-p5-once-[a-f0-9]{64}$'
     OR p_envelope_sha256 IS NULL OR p_envelope_sha256 !~ '^[a-f0-9]{64}$'
     OR p_session_fence IS NULL OR p_session_fence !~ '^[a-f0-9]{64}$'
     OR p_step_index IS NULL OR p_step_index < 0 OR p_step_index > 20
     OR p_evidence_canonical IS NULL
     OR pg_catalog.octet_length(p_evidence_canonical) < 2
     OR pg_catalog.octet_length(p_evidence_canonical) > 8192
     OR p_evidence_sha256 IS NULL OR p_evidence_sha256 !~ '^[a-f0-9]{64}$'
     OR pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(p_evidence_canonical, 'UTF8')), 'hex') <> p_evidence_sha256 THEN
    RAISE EXCEPTION 'P5_ONCE_PARAM_INVALID';
  END IF;

  SELECT * INTO res
    FROM general_p5_once.reservation
   WHERE singleton
     AND permit_id = p_permit_id
     AND envelope_sha256 = p_envelope_sha256
     AND status = 'RESERVED'
     AND admission_backend_pid = pg_catalog.pg_backend_pid()
     AND admission_fence_sha256 = pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(p_session_fence, 'UTF8')), 'hex')
     FOR UPDATE;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'P5_ONCE_EVIDENCE_DENIED';
  END IF;

  SELECT pg_catalog.count(*) INTO v_next FROM general_p5_once.call_evidence;
  IF v_next <> p_step_index THEN
    RAISE EXCEPTION 'P5_ONCE_EVIDENCE_ORDER_DENIED';
  END IF;

  INSERT INTO general_p5_once.call_evidence (step_index, permit_id, evidence_canonical, evidence_sha256)
  VALUES (p_step_index, res.permit_id, p_evidence_canonical, p_evidence_sha256);

  RETURN pg_catalog.jsonb_build_object(
    'status', res.status,
    'permit_id', res.permit_id,
    'reserved_micro', res.reserved_micro,
    'step_index', p_step_index,
    'evidence_sha256', p_evidence_sha256
  );
END
$function$;

-- Record the final observed receipt. reserved_micro stays 50000; status becomes
-- SETTLED_PENDING_AUDIT (awaiting the owner's independent audit). Nothing is released.
CREATE FUNCTION general_p5_once.settle_run(
  p_permit_id text,
  p_envelope_sha256 text,
  p_session_fence text,
  p_observed_actual_micro bigint,
  p_provider_calls integer,
  p_receipt_sha256 text,
  p_evidence_canonical text,
  p_evidence_sha256 text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
SET lock_timeout = '3s'
AS $function$
DECLARE
  res general_p5_once.reservation%ROWTYPE;
  v_evidence_count integer;
BEGIN
  IF session_user <> 'general_lab_p5_once' OR pg_catalog.current_database() <> 'general_lab' THEN
    RAISE EXCEPTION 'P5_ONCE_SCOPE_DENIED';
  END IF;

  IF p_permit_id IS NULL OR p_permit_id !~ '^g26-p5-once-[a-f0-9]{64}$'
     OR p_envelope_sha256 IS NULL OR p_envelope_sha256 !~ '^[a-f0-9]{64}$'
     OR p_session_fence IS NULL OR p_session_fence !~ '^[a-f0-9]{64}$'
     OR p_observed_actual_micro IS NULL OR p_observed_actual_micro < 0 OR p_observed_actual_micro > 50000
     OR p_provider_calls IS NULL OR p_provider_calls <> 21
     OR p_receipt_sha256 IS NULL OR p_receipt_sha256 !~ '^[a-f0-9]{64}$'
     OR p_evidence_canonical IS NULL
     OR pg_catalog.octet_length(p_evidence_canonical) < 2
     OR pg_catalog.octet_length(p_evidence_canonical) > 65536
     OR p_evidence_sha256 IS NULL OR p_evidence_sha256 !~ '^[a-f0-9]{64}$'
     OR p_receipt_sha256 <> p_evidence_sha256
     OR pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(p_evidence_canonical, 'UTF8')), 'hex') <> p_evidence_sha256 THEN
    RAISE EXCEPTION 'P5_ONCE_PARAM_INVALID';
  END IF;

  SELECT pg_catalog.count(*) INTO v_evidence_count
    FROM general_p5_once.call_evidence
   WHERE permit_id = p_permit_id;
  IF v_evidence_count <> 21 THEN
    RAISE EXCEPTION 'P5_ONCE_EVIDENCE_INCOMPLETE';
  END IF;

  UPDATE general_p5_once.reservation
     SET status = 'SETTLED_PENDING_AUDIT',
         observed_actual_micro = p_observed_actual_micro,
         observed_unused_micro_pending_audit = reserved_micro - p_observed_actual_micro,
         provider_calls = p_provider_calls,
         receipt_sha256 = p_receipt_sha256,
         evidence_canonical = p_evidence_canonical,
         evidence_sha256 = p_evidence_sha256,
         recorded_at = pg_catalog.clock_timestamp()
   WHERE singleton
     AND permit_id = p_permit_id
     AND envelope_sha256 = p_envelope_sha256
     AND status = 'RESERVED'
     AND admission_backend_pid = pg_catalog.pg_backend_pid()
     AND admission_fence_sha256 = pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(p_session_fence, 'UTF8')), 'hex')
     AND p_observed_actual_micro <= reserved_micro
   RETURNING * INTO res;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'P5_ONCE_SETTLE_DENIED';
  END IF;

  RETURN pg_catalog.jsonb_build_object(
    'status', res.status,
    'permit_id', res.permit_id,
    'reserved_micro', res.reserved_micro,
    'observed_actual_micro', res.observed_actual_micro,
    'observed_unused_micro_pending_audit', res.observed_unused_micro_pending_audit,
    'provider_calls', res.provider_calls,
    'receipt_sha256', res.receipt_sha256,
    'evidence_sha256', res.evidence_sha256
  );
END
$function$;

CREATE FUNCTION general_p5_once.mark_uncertain(
  p_permit_id text,
  p_envelope_sha256 text,
  p_provider_calls integer
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
SET lock_timeout = '3s'
AS $function$
DECLARE
  res general_p5_once.reservation%ROWTYPE;
BEGIN
  IF session_user <> 'general_lab_p5_once' OR pg_catalog.current_database() <> 'general_lab' THEN
    RAISE EXCEPTION 'P5_ONCE_SCOPE_DENIED';
  END IF;

  IF p_permit_id IS NULL OR p_permit_id !~ '^g26-p5-once-[a-f0-9]{64}$'
     OR p_envelope_sha256 IS NULL OR p_envelope_sha256 !~ '^[a-f0-9]{64}$'
     OR p_provider_calls IS NULL OR p_provider_calls < 0 OR p_provider_calls > 21 THEN
    RAISE EXCEPTION 'P5_ONCE_PARAM_INVALID';
  END IF;

  -- Preserves the full 50,000 micro-USD reservation untouched until independent owner audit.
  -- Deliberately not fenced to the admission session: freezing is always safe.
  UPDATE general_p5_once.reservation
     SET status = 'UNCERTAIN_FROZEN',
         provider_calls = GREATEST(provider_calls, p_provider_calls),
         frozen_at = pg_catalog.clock_timestamp()
   WHERE singleton
     AND permit_id = p_permit_id
     AND envelope_sha256 = p_envelope_sha256
     AND status = 'RESERVED'
   RETURNING * INTO res;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'P5_ONCE_UNCERTAIN_DENIED';
  END IF;

  RETURN pg_catalog.jsonb_build_object(
    'status', res.status,
    'permit_id', res.permit_id,
    'reserved_micro', res.reserved_micro,
    'provider_calls', res.provider_calls
  );
END
$function$;

-- OWNER ONLY. Separate step after the independent receipt audit. Records the audited actual
-- cost; reserved_micro stays 50000 and the row keeps blocking any new dispatch forever.
-- NOT granted to general_lab_p5_once.
CREATE FUNCTION general_p5_once.owner_close_after_audit(
  p_audit_ref text,
  p_audited_actual_micro bigint
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
SET lock_timeout = '3s'
AS $function$
DECLARE
  res general_p5_once.reservation%ROWTYPE;
BEGIN
  IF session_user <> 'general_lab_owner' OR pg_catalog.current_database() <> 'general_lab' THEN
    RAISE EXCEPTION 'P5_ONCE_OWNER_ONLY';
  END IF;

  IF p_audit_ref IS NULL OR p_audit_ref !~ '^[A-Za-z0-9:/._#-]{8,200}$'
     OR p_audited_actual_micro IS NULL OR p_audited_actual_micro < 0 OR p_audited_actual_micro > 50000 THEN
    RAISE EXCEPTION 'P5_ONCE_PARAM_INVALID';
  END IF;

  UPDATE general_p5_once.reservation
     SET status = 'CLOSED_AFTER_AUDIT',
         audit_ref = p_audit_ref,
         audited_actual_micro = p_audited_actual_micro,
         closed_at = pg_catalog.clock_timestamp()
   WHERE singleton
     AND status IN ('SETTLED_PENDING_AUDIT', 'UNCERTAIN_FROZEN')
   RETURNING * INTO res;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'P5_ONCE_CLOSE_DENIED';
  END IF;

  RETURN pg_catalog.jsonb_build_object(
    'status', res.status,
    'permit_id', res.permit_id,
    'reserved_micro', res.reserved_micro,
    'observed_actual_micro', res.observed_actual_micro,
    'audited_actual_micro', res.audited_actual_micro,
    'audit_ref', res.audit_ref
  );
END
$function$;

-- Read-only confirmation immediately before every paid DeepSeek POST.
-- Only the admitting session holding the fence can confirm an active reservation.
CREATE FUNCTION general_p5_once.confirm_fence(
  p_permit_id text,
  p_envelope_sha256 text,
  p_session_fence text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
SET lock_timeout = '3s'
AS $function$
DECLARE
  res general_p5_once.reservation%ROWTYPE;
  v_count integer;
  v_login boolean;
BEGIN
  IF session_user <> 'general_lab_p5_once' OR pg_catalog.current_database() <> 'general_lab' THEN
    RAISE EXCEPTION 'P5_ONCE_SCOPE_DENIED';
  END IF;
  IF p_permit_id IS NULL OR p_permit_id !~ '^g26-p5-once-[a-f0-9]{64}$'
     OR p_envelope_sha256 IS NULL OR p_envelope_sha256 !~ '^[a-f0-9]{64}$'
     OR p_session_fence IS NULL OR p_session_fence !~ '^[a-f0-9]{64}$' THEN
    RAISE EXCEPTION 'P5_ONCE_PARAM_INVALID';
  END IF;

  SELECT * INTO res
    FROM general_p5_once.reservation
   WHERE singleton
     AND permit_id = p_permit_id
     AND envelope_sha256 = p_envelope_sha256
     AND status = 'RESERVED'
     AND admission_backend_pid = pg_catalog.pg_backend_pid()
     AND admission_fence_sha256 = pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(p_session_fence, 'UTF8')), 'hex')
     FOR SHARE;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'DURABLE_FENCE_INVALID';
  END IF;

  SELECT pg_catalog.count(*) INTO v_count
    FROM general_p5_once.call_evidence
   WHERE permit_id = res.permit_id;
  SELECT rolcanlogin INTO v_login
    FROM pg_catalog.pg_roles
   WHERE rolname = 'general_lab_p5_once';

  IF v_login IS DISTINCT FROM false THEN
    RAISE EXCEPTION 'DURABLE_FENCE_INVALID';
  END IF;

  RETURN pg_catalog.jsonb_build_object(
    'status', res.status,
    'permit_id', res.permit_id,
    'envelope_sha256', res.envelope_sha256,
    'run_id', res.run_id,
    'source_sha', res.source_sha,
    'plan_sha256', res.plan_sha256,
    'reserved_micro', res.reserved_micro,
    'legacy_hold_micro', res.legacy_hold_micro,
    'evidence_count', v_count,
    'login_revoked', true,
    'session_owned', true
  );
END
$function$;

ALTER FUNCTION general_p5_once.admit_and_reserve(text, text, text, text, text, text) OWNER TO general_lab_owner;
ALTER FUNCTION general_p5_once.record_call_evidence(text, text, text, integer, text, text) OWNER TO general_lab_owner;
ALTER FUNCTION general_p5_once.settle_run(text, text, text, bigint, integer, text, text, text) OWNER TO general_lab_owner;
ALTER FUNCTION general_p5_once.mark_uncertain(text, text, integer) OWNER TO general_lab_owner;
ALTER FUNCTION general_p5_once.owner_close_after_audit(text, bigint) OWNER TO general_lab_owner;

REVOKE ALL ON FUNCTION general_p5_once.admit_and_reserve(text, text, text, text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION general_p5_once.record_call_evidence(text, text, text, integer, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION general_p5_once.settle_run(text, text, text, bigint, integer, text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION general_p5_once.mark_uncertain(text, text, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION general_p5_once.owner_close_after_audit(text, bigint) FROM PUBLIC, general_lab_p5_once;

GRANT EXECUTE ON FUNCTION general_p5_once.admit_and_reserve(text, text, text, text, text, text) TO general_lab_p5_once;
GRANT EXECUTE ON FUNCTION general_p5_once.record_call_evidence(text, text, text, integer, text, text) TO general_lab_p5_once;
GRANT EXECUTE ON FUNCTION general_p5_once.settle_run(text, text, text, bigint, integer, text, text, text) TO general_lab_p5_once;
GRANT EXECUTE ON FUNCTION general_p5_once.mark_uncertain(text, text, integer) TO general_lab_p5_once;

ALTER FUNCTION general_p5_once.confirm_fence(text, text, text) OWNER TO general_lab_owner;
REVOKE ALL ON FUNCTION general_p5_once.confirm_fence(text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION general_p5_once.confirm_fence(text, text, text) TO general_lab_p5_once;

COMMIT;

-- ============================================================================
-- OWNER POST-INSTALL READBACK (read-only; run as general_lab_owner after install):
--   SELECT rolname, rolcanlogin, rolconnlimit, rolsuper, rolcreaterole FROM pg_roles
--    WHERE rolname IN ('general_lab_p5_once', 'general_lab_owner');
--   SELECT r.rolname AS member, g.rolname AS granted_role, m.admin_option
--     FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.member JOIN pg_roles g ON g.oid = m.roleid
--    WHERE g.rolname = 'general_lab_p5_once' OR r.rolname = 'general_lab_p5_once';
--   SELECT n.nspname, pg_get_userbyid(n.nspowner) AS owner, n.nspacl FROM pg_namespace n
--    WHERE n.nspname = 'general_p5_once';
--   SELECT c.relname, pg_get_userbyid(c.relowner) AS owner, c.relacl FROM pg_class c
--    JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'general_p5_once';
--   SELECT p.proname, pg_get_userbyid(p.proowner) AS owner, p.prosecdef, p.proconfig, p.proacl
--     FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'general_p5_once';
--   SELECT defaclrole::regrole, defaclnamespace::regnamespace, defaclobjtype, defaclacl
--     FROM pg_default_acl;
--   Expect: role NOLOGIN, connlimit 1; owner ADMIN on it; runner has USAGE on schema only,
--   no table privileges; owner_close_after_audit executable by owner only; all functions
--   SECURITY DEFINER with search_path=pg_catalog, pg_temp.
--
-- OWNER RUN-TIME PERMIT TEMPLATE (execute only after merging PR #195, creating
-- the lab secrets, and dispatching the single workflow run waiting on 'lab'):
--
-- 1. Compute permit_id, envelope_sha256, owner_gate_sha256, plan_sha256 locally
--    using p5_authority.build_authorization_envelope(...) with the exact run_id,
--    main commit SHA, prior_exposure_micro, and SHA-256 of GENERAL_LAB_P5_DEEPSEEK_API_KEY
--    (GPT runs via ChatGPT Plus / Codex quota; no OpenAI API key is required).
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
--
-- OWNER POST-AUDIT CLOSE (only after independent audit of the exact receipt bytes,
-- recounted costs and hash match; never enables a new dispatch):
--    SELECT general_p5_once.owner_close_after_audit('<audit-comment-or-artifact-ref>', <audited_actual_micro>);
-- ============================================================================
