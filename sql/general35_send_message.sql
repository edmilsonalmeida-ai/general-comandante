-- LAB only; apply as trusted schema owner after review.
BEGIN;
CREATE OR REPLACE FUNCTION general_colony35.send_message(
  p_sender text, p_session uuid, p_recipient text, p_message uuid, p_payload jsonb, p_reply uuid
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
  IF p_reply IS NOT NULL AND NOT EXISTS (SELECT 1 FROM general_colony35.message m JOIN general_colony35.ack a ON a.message_id=m.message_id WHERE m.message_id=p_reply AND m.sender=p_recipient AND m.recipient=p_sender AND a.recipient=p_sender) THEN RAISE EXCEPTION 'Invalid reply correlation' USING ERRCODE='42501'; END IF;
  INSERT INTO general_colony35.message(message_id,sender,recipient,sender_session,payload,reply_to)
    VALUES(p_message,p_sender,p_recipient,p_session,p_payload,p_reply) ON CONFLICT(message_id) DO NOTHING;
  SELECT * INTO STRICT existing FROM general_colony35.message WHERE message_id=p_message;
  IF (existing.sender,existing.recipient,existing.sender_session,existing.payload,existing.reply_to)
    IS DISTINCT FROM (p_sender,p_recipient,p_session,p_payload,p_reply)
  THEN RAISE EXCEPTION 'Message receipt conflict'; END IF;
  RETURN p_message;
END $$;
REVOKE ALL ON FUNCTION general_colony35.send_message(text,uuid,text,uuid,jsonb,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION general_colony35.send_message(text,uuid,text,uuid,jsonb,uuid) TO general35_general, general35_micelio;
CREATE OR REPLACE FUNCTION general_colony35.ack_message(p_agent text,p_session uuid,p_message uuid)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $
BEGIN
  IF current_setting('role') NOT IN ('general35_general','general35_micelio')
    OR NOT EXISTS (SELECT 1 FROM general_colony35.identity WHERE agent_id=p_agent AND authority='postgres-role' AND principal=current_setting('role'))
    OR NOT EXISTS (SELECT 1 FROM general_colony35.message WHERE message_id=p_message AND recipient=p_agent)
  THEN RAISE EXCEPTION 'Unauthorized acknowledgement' USING ERRCODE='42501'; END IF;
  PERFORM 1 FROM general_colony35.session WHERE session_id=p_session AND agent_id=p_agent AND closed_at IS NULL FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Inactive session' USING ERRCODE='42501'; END IF;
  INSERT INTO general_colony35.ack(message_id,recipient,recipient_session) VALUES(p_message,p_agent,p_session) ON CONFLICT(message_id) DO NOTHING;
  RETURN p_message;
END $;
REVOKE ALL ON FUNCTION general_colony35.ack_message(text,uuid,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION general_colony35.ack_message(text,uuid,uuid) TO general35_general, general35_micelio;
COMMIT;
