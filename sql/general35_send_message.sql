-- LAB only; apply as trusted schema owner after review.
BEGIN;
CREATE OR REPLACE FUNCTION general_colony35.send_message(
  p_sender text, p_session uuid, p_recipient text, p_message uuid, p_payload jsonb
) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE existing general_colony35.message%ROWTYPE;
BEGIN
  -- SET LOCAL ROLE is set by the trusted broker; session_user is not the agent.
  IF current_setting('role') NOT IN ('general35_general','general35_micelio')
    OR NOT EXISTS (SELECT 1 FROM general_colony35.identity
      WHERE agent_id=p_sender AND authority='postgres-role' AND principal=current_setting('role'))
    OR p_sender=p_recipient OR p_payload IS NULL OR octet_length(p_payload::text)>65536
    OR NOT EXISTS (SELECT 1 FROM general_colony35.identity WHERE agent_id=p_recipient
      AND authority='postgres-role' AND principal IN ('general35_general','general35_micelio'))
  THEN RAISE EXCEPTION 'Unauthorized message' USING ERRCODE='42501'; END IF;
  PERFORM 1 FROM general_colony35.session WHERE session_id=p_session AND agent_id=p_sender AND closed_at IS NULL FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Inactive session' USING ERRCODE='42501'; END IF;
  INSERT INTO general_colony35.message(message_id,sender,recipient,sender_session,payload)
    VALUES(p_message,p_sender,p_recipient,p_session,p_payload) ON CONFLICT(message_id) DO NOTHING;
  SELECT * INTO STRICT existing FROM general_colony35.message WHERE message_id=p_message;
  IF (existing.sender,existing.recipient,existing.sender_session,existing.payload)
    IS DISTINCT FROM (p_sender,p_recipient,p_session,p_payload)
  THEN RAISE EXCEPTION 'Message receipt conflict'; END IF;
  RETURN p_message;
END $$;
REVOKE ALL ON FUNCTION general_colony35.send_message(text,uuid,text,uuid,jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION general_colony35.send_message(text,uuid,text,uuid,jsonb) TO general35_general, general35_micelio;
COMMIT;
