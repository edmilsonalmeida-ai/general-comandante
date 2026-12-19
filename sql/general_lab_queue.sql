-- GENERAL-ENG-001: additive synthetic queue candidate; no external I/O.
-- Apply as a trusted non-runtime owner in the GENERAL lab database only.
BEGIN;
DO $guard$
BEGIN
  IF current_database() <> 'general_lab' THEN
    RAISE EXCEPTION 'GENERAL_LAB_DATABASE_REQUIRED';
  END IF;
END;
$guard$;

CREATE SCHEMA general_lab_queue;
REVOKE ALL ON SCHEMA general_lab_queue FROM PUBLIC;
CREATE TABLE general_lab_queue.job (
  id text PRIMARY KEY CHECK (id ~ '^g26-[a-z0-9][a-z0-9-]{0,79}$'),
  request_digest text NOT NULL CHECK (request_digest ~ '^[0-9a-f]{64}$'),
  operation text NOT NULL CHECK (operation = 'synthetic_readback'),
  state text NOT NULL DEFAULT 'queued'
    CHECK (state IN ('queued','leased','dispatched','uncertain','complete')),
  fence bigint NOT NULL DEFAULT 0 CHECK (fence >= 0),
  worker text CHECK (worker ~ '^lab-[a-z0-9][a-z0-9-]{0,59}$'),
  lease_until timestamptz,
  receipt_digest text CHECK (receipt_digest ~ '^[0-9a-f]{64}$'),
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  changed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  CHECK ((state IN ('leased','dispatched')) = (lease_until IS NOT NULL)),
  CHECK ((state = 'queued') = (worker IS NULL)),
  CHECK ((state = 'complete') = (receipt_digest IS NOT NULL))
);
CREATE INDEX queue_pick ON general_lab_queue.job(state, lease_until, created_at, id)
  WHERE state IN ('queued','leased','dispatched');

CREATE FUNCTION general_lab_queue.submit(p_id text, p_digest text, p_operation text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp
AS $$
DECLARE v general_lab_queue.job%ROWTYPE;
BEGIN
  IF p_id IS NULL OR p_id !~ '^g26-[a-z0-9][a-z0-9-]{0,79}$'
      OR p_digest IS NULL OR p_digest !~ '^[0-9a-f]{64}$'
      OR p_operation IS DISTINCT FROM 'synthetic_readback' THEN
    RAISE EXCEPTION 'GENERAL_QUEUE_INVALID_REQUEST' USING ERRCODE='22023';
  END IF;
  INSERT INTO general_lab_queue.job(id,request_digest,operation)
  VALUES(p_id,p_digest,p_operation) ON CONFLICT(id) DO NOTHING;
  SELECT * FROM general_lab_queue.job WHERE id=p_id INTO STRICT v;
  IF v.request_digest <> p_digest OR v.operation <> p_operation THEN
    RAISE EXCEPTION 'GENERAL_QUEUE_IDEMPOTENCY_CONFLICT' USING ERRCODE='22023';
  END IF;
  RETURN v.state;
END; $$;

CREATE FUNCTION general_lab_queue.sweep()
RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp
AS $$
DECLARE n integer;
BEGIN
  -- Bound each sweep; competing sweepers skip rows held by another actor.
  WITH expired AS (
    SELECT id FROM general_lab_queue.job
     WHERE state='dispatched' AND lease_until <= statement_timestamp()
     ORDER BY lease_until,id LIMIT 64 FOR UPDATE SKIP LOCKED
  )
  UPDATE general_lab_queue.job j SET state='uncertain',lease_until=NULL,changed_at=clock_timestamp()
  FROM expired e WHERE j.id=e.id;
  GET DIAGNOSTICS n=ROW_COUNT;
  RETURN n;
END; $$;

CREATE FUNCTION general_lab_queue.claim(p_worker text,p_seconds integer DEFAULT 60)
RETURNS TABLE(id text, request_digest text, operation text, fence bigint, lease_until timestamptz)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp
AS $$
BEGIN
  IF p_worker IS NULL OR p_worker !~ '^lab-[a-z0-9][a-z0-9-]{0,59}$'
      OR p_seconds IS NULL OR p_seconds NOT BETWEEN 1 AND 600 THEN
    RAISE EXCEPTION 'GENERAL_QUEUE_INVALID_LEASE' USING ERRCODE='22023';
  END IF;
  PERFORM general_lab_queue.sweep();
  RETURN QUERY WITH next_job AS (
    SELECT j.id FROM general_lab_queue.job j
     WHERE j.state='queued' OR (j.state='leased' AND j.lease_until <= clock_timestamp())
     ORDER BY j.created_at,j.id LIMIT 1 FOR UPDATE SKIP LOCKED
  )
  UPDATE general_lab_queue.job j
     SET state='leased',worker=p_worker,fence=j.fence+1,
         lease_until=clock_timestamp()+make_interval(secs=>p_seconds),changed_at=clock_timestamp()
    FROM next_job n WHERE j.id=n.id
  RETURNING j.id,j.request_digest,j.operation,j.fence,j.lease_until;
END; $$;

CREATE FUNCTION general_lab_queue.renew(p_id text,p_worker text,p_fence bigint,p_seconds integer)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp
AS $$
BEGIN
  IF p_seconds IS NULL OR p_seconds NOT BETWEEN 1 AND 600 THEN
    RAISE EXCEPTION 'GENERAL_QUEUE_INVALID_LEASE' USING ERRCODE='22023';
  END IF;
  UPDATE general_lab_queue.job j
  SET lease_until=greatest(j.lease_until,clock_timestamp()+make_interval(secs=>p_seconds)),
      changed_at=clock_timestamp()
  WHERE j.id=p_id AND j.worker=p_worker AND j.fence=p_fence
    AND j.state IN ('leased','dispatched') AND j.lease_until > clock_timestamp();
  RETURN FOUND;
END; $$;

CREATE FUNCTION general_lab_queue.mark_dispatched(p_id text,p_worker text,p_fence bigint)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp
AS $$
BEGIN
  -- Caller must COMMIT and observe true before any effect. If ACK is lost, do not dispatch.
  UPDATE general_lab_queue.job j SET state='dispatched',changed_at=clock_timestamp()
  WHERE j.id=p_id AND j.worker=p_worker AND j.fence=p_fence
    AND j.state='leased' AND j.lease_until > clock_timestamp();
  RETURN FOUND;
END; $$;

CREATE FUNCTION general_lab_queue.complete(p_id text,p_worker text,p_fence bigint,p_receipt_digest text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp
AS $$
BEGIN
  IF p_receipt_digest IS NULL OR p_receipt_digest !~ '^[0-9a-f]{64}$' THEN
    RAISE EXCEPTION 'GENERAL_QUEUE_INVALID_RECEIPT' USING ERRCODE='22023';
  END IF;
  UPDATE general_lab_queue.job j
     SET state='complete',lease_until=NULL,receipt_digest=p_receipt_digest,changed_at=clock_timestamp()
   WHERE j.id=p_id AND j.worker=p_worker AND j.fence=p_fence AND j.state='dispatched'
     AND j.lease_until > clock_timestamp();
  RETURN FOUND;
END; $$;

CREATE FUNCTION general_lab_queue.status(p_id text)
RETURNS TABLE(state text,fence bigint,receipt_digest text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp
AS $$
  SELECT j.state,j.fence,j.receipt_digest FROM general_lab_queue.job j WHERE j.id=p_id;
$$;

REVOKE ALL ON ALL TABLES IN SCHEMA general_lab_queue FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA general_lab_queue FROM PUBLIC;
COMMIT;
