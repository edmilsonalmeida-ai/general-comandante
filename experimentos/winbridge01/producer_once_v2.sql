-- GENERAL LAB only. Install once as the queue owner in a single transaction.
-- No login or permit until the approved dispatch has an immutable job id.
BEGIN;
DO $guard$
BEGIN
  IF current_database() <> 'general_lab' OR current_user <> session_user OR
     (SELECT nspowner FROM pg_namespace WHERE nspname = 'general_lab_queue')
       IS DISTINCT FROM current_user::regrole::oid THEN
    RAISE EXCEPTION 'LAB_OWNER_REQUIRED';
  END IF;
END $guard$;
-- next
CREATE ROLE general_lab_p2_once NOLOGIN NOINHERIT CONNECTION LIMIT 1;
-- next
ALTER ROLE general_lab_p2_once SET search_path = pg_catalog, pg_temp;
-- next
ALTER ROLE general_lab_p2_once SET statement_timeout = '15s';
-- next
ALTER ROLE general_lab_p2_once SET idle_in_transaction_session_timeout = '15s';
-- next
GRANT CONNECT ON DATABASE general_lab TO general_lab_p2_once;
-- next
CREATE SCHEMA general_p2_once;
-- next
REVOKE ALL ON SCHEMA general_p2_once FROM PUBLIC;
-- next
CREATE TABLE general_p2_once.permit (
  singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
  id text NOT NULL CHECK (id ~ '^g26-handoff-[0-9a-f]{64}$'),
  request_digest text NOT NULL CHECK (request_digest ~ '^[0-9a-f]{64}$'),
  expires_at timestamptz NOT NULL,
  consumed_at timestamptz,
  CHECK (consumed_at IS NULL OR consumed_at < expires_at)
);
-- next
REVOKE ALL ON general_p2_once.permit FROM PUBLIC, general_lab_p2_once;
-- next
CREATE FUNCTION general_p2_once.reserve(p_id text, p_digest text, p_context jsonb, p_proof bytea)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, pg_temp SET lock_timeout = '3s'
AS $reserve$
DECLARE
  pin general_lab_queue.executor_pin_v2%ROWTYPE;
  expected jsonb;
BEGIN
  IF session_user <> 'general_lab_p2_once' OR current_database() <> 'general_lab'
     OR octet_length(p_proof) IS DISTINCT FROM 64
     OR (p_context->>'lease_nonce' ~ '^[0-9a-f]{64}$') IS NOT TRUE THEN
    RAISE EXCEPTION 'ONCE_SCOPE_DENIED';
  END IF;
  SELECT * INTO STRICT pin FROM general_lab_queue.executor_pin_v2
    WHERE active AND host='win-desktop-17h2jdj' AND worker='lab-win-producer' FOR SHARE;
  expected := jsonb_build_object('host',pin.host, 'worker',pin.worker, 'epoch',pin.epoch,
    'generation',pin.generation, 'seal',pin.seal, 'queue_instance',pin.queue_instance,
    'fence',1, 'lease_nonce',p_context->>'lease_nonce');
  IF p_context IS DISTINCT FROM expected THEN
    RAISE EXCEPTION 'ONCE_PIN_DENIED';
  END IF;
  UPDATE general_p2_once.permit SET consumed_at=clock_timestamp()
   WHERE singleton AND id=p_id AND request_digest=p_digest
     AND consumed_at IS NULL AND expires_at > clock_timestamp();
  IF NOT FOUND THEN
    RAISE EXCEPTION 'ONCE_PERMIT_DENIED';
  END IF;
  -- Only this synthetic job. No generic claim, execution, dispatch or receipt rights.
  INSERT INTO general_lab_queue.job(id,request_digest,operation,state,worker,fence,lease_until)
    VALUES (p_id,p_digest,'synthetic_readback','leased',pin.worker,1,
            clock_timestamp()+interval '15 seconds');
  INSERT INTO general_lab_queue.lease_v2(id,fence,context,proof)
    VALUES (p_id,1,expected,p_proof);
  -- Atomic with the reservation. The consumed permit also bars reuse in this session.
  ALTER ROLE general_lab_p2_once NOLOGIN PASSWORD NULL;
  RETURN encode(sha256(p_proof),'hex');
END $reserve$;
-- next
REVOKE ALL ON FUNCTION general_p2_once.reserve(text,text,jsonb,bytea) FROM PUBLIC;
-- next
GRANT USAGE ON SCHEMA general_p2_once TO general_lab_p2_once;
-- next
GRANT EXECUTE ON FUNCTION general_p2_once.reserve(text,text,jsonb,bytea) TO general_lab_p2_once;
COMMIT;
