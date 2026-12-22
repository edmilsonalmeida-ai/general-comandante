-- Disposable, empty PostgreSQL cluster only. Matches the pre-existing LAB P0 schema.
CREATE ROLE general35_host LOGIN NOINHERIT NOBYPASSRLS;
CREATE ROLE general35_general NOLOGIN NOINHERIT NOBYPASSRLS;
CREATE ROLE general35_micelio NOLOGIN NOINHERIT NOBYPASSRLS;
CREATE SCHEMA general_colony35;
REVOKE ALL ON SCHEMA general_colony35 FROM PUBLIC;
SET search_path TO general_colony35,pg_catalog;
CREATE TABLE identity (
    agent_id text PRIMARY KEY, authority text NOT NULL, principal text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), UNIQUE (authority,principal)
);
CREATE TABLE session (
    session_id uuid PRIMARY KEY, agent_id text NOT NULL REFERENCES identity,
    opened_at timestamptz NOT NULL DEFAULT now(), closed_at timestamptz,
    UNIQUE(session_id,agent_id), CHECK (closed_at IS NULL OR closed_at>=opened_at)
);
CREATE TABLE memory (
    agent_id text NOT NULL REFERENCES identity, memory_key text NOT NULL,
    version bigint NOT NULL CHECK(version>0), payload jsonb NOT NULL, session_id uuid NOT NULL,
    PRIMARY KEY(agent_id,memory_key,version),
    FOREIGN KEY(session_id,agent_id) REFERENCES session(session_id,agent_id)
);
CREATE TABLE message (
    message_id uuid PRIMARY KEY, sender text NOT NULL, recipient text NOT NULL REFERENCES identity,
    sender_session uuid NOT NULL, reply_to uuid REFERENCES message, payload jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), CHECK(sender<>recipient),
    UNIQUE(message_id,recipient), FOREIGN KEY(sender_session,sender) REFERENCES session(session_id,agent_id)
);
CREATE TABLE ack (
    message_id uuid PRIMARY KEY, recipient text NOT NULL, recipient_session uuid NOT NULL,
    acknowledged_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY(message_id,recipient) REFERENCES message(message_id,recipient),
    FOREIGN KEY(recipient_session,recipient) REFERENCES session(session_id,agent_id)
);
DO $rls$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['identity','session','message','ack','memory'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',t);
    END LOOP;
END
$rls$;
CREATE POLICY own_identity ON identity FOR SELECT
 USING (authority='postgres-role' AND principal=current_user::text);
CREATE POLICY own_session ON session FOR SELECT USING (agent_id IN (SELECT agent_id FROM identity));
CREATE POLICY own_memory_read ON memory FOR SELECT USING (agent_id IN (SELECT agent_id FROM identity));
CREATE POLICY own_memory_insert ON memory FOR INSERT
 WITH CHECK (agent_id IN (SELECT agent_id FROM identity)
   AND EXISTS (SELECT 1 FROM session s WHERE s.session_id=memory.session_id
               AND s.agent_id=memory.agent_id AND s.closed_at IS NULL));
CREATE POLICY own_message_read ON message FOR SELECT
 USING (sender IN (SELECT agent_id FROM identity) OR recipient IN (SELECT agent_id FROM identity));
CREATE POLICY own_ack_read ON ack FOR SELECT USING (recipient IN (SELECT agent_id FROM identity));
RESET search_path;
