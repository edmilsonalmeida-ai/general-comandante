-- LAB only. Apply atop general_lab_queue.sql as its trusted owner.
BEGIN;
DO $guard$ BEGIN
 IF current_database() <> 'general_lab' THEN
   RAISE EXCEPTION 'GENERAL_LAB_DATABASE_REQUIRED';
 END IF;
END $guard$;
CREATE SCHEMA general_queue_drill;
REVOKE ALL ON SCHEMA general_queue_drill FROM PUBLIC;
CREATE TABLE general_queue_drill.job (LIKE general_lab_queue.job INCLUDING ALL);
CREATE TABLE general_queue_drill.effect (
 id text PRIMARY KEY,
 fence bigint NOT NULL CHECK(fence=2),
 receipt text NOT NULL CHECK(receipt ~ '^[0-9a-f]{64}$')
);
CREATE FUNCTION general_queue_drill.step(p_id text,p_step text)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $body$
DECLARE
 j general_queue_drill.job%ROWTYPE;
 outcome text;
 receipt text;
 effects integer;
 affected integer;
BEGIN
 IF p_id IS NULL OR p_id !~ '^g26-drill-[0-9]{1,20}-[0-9]{1,8}$'
    OR p_step IS NULL OR p_step NOT IN ('claim_a','claim_b','complete_b','inspect') THEN
    RAISE EXCEPTION 'GENERAL_DRILL_INVALID_INPUT' USING ERRCODE='22023';
 END IF;
 IF p_step='claim_a' THEN
    INSERT INTO general_queue_drill.job(id,request_digest,operation)
    VALUES(p_id,encode(sha256(convert_to(p_id,'UTF8')),'hex'),'synthetic_readback') ON CONFLICT(id) DO NOTHING;
 END IF;
 -- Only this drill ID is ever inspected or locked. Do not consume the general queue.
 SELECT * INTO j FROM general_queue_drill.job WHERE id=p_id FOR UPDATE;
 IF NOT FOUND THEN RETURN jsonb_build_object('outcome','waiting'); END IF;
 IF p_step='claim_a' THEN
   IF j.state='queued' AND j.fence=0 THEN
     UPDATE general_queue_drill.job SET state='leased',worker='lab-drill-a',fence=1,
       lease_until=clock_timestamp()+interval '15 seconds',changed_at=clock_timestamp() WHERE id=p_id;
     outcome:='claimed_a';
   ELSE outcome:='already_claimed'; END IF;
 ELSIF p_step='claim_b' THEN
   IF j.state='complete' THEN outcome:='replayed';
   ELSIF j.state='leased' AND j.worker='lab-drill-a' AND j.fence=1
         AND j.lease_until<=clock_timestamp() THEN
     UPDATE general_queue_drill.job SET worker='lab-drill-b',fence=2,
        lease_until=clock_timestamp()+interval '90 seconds',changed_at=clock_timestamp() WHERE id=p_id;
     outcome:='reclaimed_b';
   ELSIF j.state='leased' AND j.worker='lab-drill-b' AND j.fence=2
         AND j.lease_until>clock_timestamp() THEN outcome:='claimed_b';
   ELSE outcome:='waiting'; END IF;
 ELSIF p_step='complete_b' THEN
   IF j.state='complete' THEN outcome:='replayed';
   ELSIF j.state='leased' AND j.worker='lab-drill-b' AND j.fence=2 AND j.lease_until>clock_timestamp() THEN
     UPDATE general_queue_drill.job SET state='dispatched' WHERE id=p_id AND worker='lab-drill-a'
       AND fence=1 AND state='leased' AND lease_until>clock_timestamp();
     IF FOUND THEN
       RAISE EXCEPTION 'GENERAL_DRILL_STALE_FENCE_ACCEPTED';
     END IF;
     UPDATE general_queue_drill.job SET state='dispatched',changed_at=clock_timestamp() WHERE id=p_id
       AND worker='lab-drill-b' AND fence=2 AND state='leased' AND lease_until>clock_timestamp();
     IF NOT FOUND THEN
       RAISE EXCEPTION 'GENERAL_DRILL_DISPATCH_NOT_ACKED';
     END IF;
     receipt:=encode(sha256(convert_to(p_id||':synthetic-effect:v1','UTF8')),'hex');
     INSERT INTO general_queue_drill.effect VALUES(p_id,2,receipt) ON CONFLICT(id) DO NOTHING;
     GET DIAGNOSTICS affected=ROW_COUNT;
     UPDATE general_queue_drill.job SET state='complete',lease_until=NULL,receipt_digest=receipt,
       changed_at=clock_timestamp() WHERE id=p_id AND worker='lab-drill-b' AND fence=2
       AND state='dispatched' AND lease_until>clock_timestamp();
     IF affected<>1 OR NOT FOUND THEN
       RAISE EXCEPTION 'GENERAL_DRILL_COMPLETION_NOT_ATOMIC';
     END IF;
     outcome:='completed_b';
   ELSE outcome:='waiting'; END IF;
 ELSE outcome:='inspected';
 END IF;
 SELECT * INTO STRICT j FROM general_queue_drill.job WHERE id=p_id;
 SELECT count(*),min(e.receipt) INTO effects,receipt FROM general_queue_drill.effect e WHERE e.id=p_id;
 RETURN jsonb_build_object('outcome',outcome,'job',j.id,'state',j.state,'worker',j.worker,
   'fence',j.fence,'effects',effects,'receipt',j.receipt_digest,
   'receipt_matches_effect',j.receipt_digest IS NOT NULL AND j.receipt_digest=receipt,
   'provider_calls',0,'cost_microusd',0);
END $body$;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA general_queue_drill FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA general_queue_drill FROM PUBLIC;
COMMIT;
