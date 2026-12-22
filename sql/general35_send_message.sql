BEGIN;
-- GENERAL LAB #35. One migration, in a single transaction on the P0 schema.
-- The installer is the trusted LAB owner. No login, password or automatic enrollment.
DO $install$
DECLARE
    r text;
BEGIN
    IF current_database() <> 'general_lab' OR
       (SELECT count(*) FROM pg_class WHERE relnamespace='general_colony35'::regnamespace
        AND relname IN ('identity','memory','session','message','ack')
        AND relkind='r' AND relrowsecurity AND relforcerowsecurity) <> 5 THEN
        RAISE EXCEPTION 'Expected the isolated P0 database with forced RLS';
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='general35_host' AND rolcanlogin
                   AND NOT (rolinherit OR rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication))
       OR EXISTS (SELECT FROM pg_auth_members WHERE member='general35_host'::regrole) THEN
        RAISE EXCEPTION 'Expected a dedicated, empty host login';
    END IF;
    SET LOCAL search_path TO pg_catalog, pg_temp;
    IF (SELECT encode(sha256(convert_to(string_agg(concat_ws('|',c.relname,p.polname,p.polcmd,
           p.polpermissive,p.polroles,pg_get_expr(p.polqual,p.polrelid),
           pg_get_expr(p.polwithcheck,p.polrelid)),E'\n'
           ORDER BY c.relname COLLATE "C",p.polname COLLATE "C"),'UTF8')),'hex')
        FROM pg_policy p JOIN pg_class c ON p.polrelid=c.oid
        WHERE c.relnamespace='general_colony35'::regnamespace
          AND c.relname IN ('identity','session','message','ack','memory'))
        IS DISTINCT FROM '748f3a3616903a3322f48882fbc808a832cd01417a6e0264a34383c32388469e' THEN
        RAISE EXCEPTION 'Review P0 policies before installing';
    END IF;
    CREATE ROLE general35_broker NOLOGIN NOINHERIT NOBYPASSRLS;
    GRANT general35_broker TO general35_host WITH INHERIT FALSE, SET TRUE;
    FOREACH r IN ARRAY ARRAY['general35_general','general35_micelio','general35_forrageiras',
          'general35_engenharia','general35_ciencias','general35_operacoes',
          'general35_governanca','general35_vigia','general35_conselho']
    LOOP
        IF r NOT IN ('general35_general','general35_micelio') THEN
            EXECUTE format('CREATE ROLE %I NOLOGIN NOINHERIT NOBYPASSRLS',r);
        END IF;
        EXECUTE format('GRANT %I TO general35_host WITH INHERIT FALSE, SET TRUE',r);
        IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname=r
             AND NOT (rolcanlogin OR rolinherit OR rolbypassrls OR rolsuper OR rolcreaterole
                      OR rolcreatedb OR rolreplication)
             AND pg_has_role('general35_host',oid,'SET')
             AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=pg_roles.oid)) THEN
            RAISE EXCEPTION 'Unsafe or missing agent role';
        END IF;
        EXECUTE format('GRANT USAGE ON SCHEMA general_colony35 TO %I',r);
        EXECUTE format('GRANT SELECT ON general_colony35.identity, general_colony35.session,
                       general_colony35.message, general_colony35.ack, general_colony35.memory TO %I',r);
        EXECUTE format('GRANT INSERT ON general_colony35.memory TO %I',r);
    END LOOP;
END
$install$;

CREATE TABLE general_colony35.broker_epoch (
    generation bigint PRIMARY KEY CHECK (generation > 0),
    epoch text UNIQUE NOT NULL,
    seal text UNIQUE NOT NULL CHECK (seal ~ '^[0-9a-f]{64}$')
);
CREATE TABLE general_colony35.broker_member (
    generation bigint NOT NULL REFERENCES general_colony35.broker_epoch,
    agent_id text NOT NULL REFERENCES general_colony35.identity,
    principal text NOT NULL CHECK (principal ~ '^general35_[a-z0-9_]{1,40}$' AND principal <> 'general35_broker'),
    revoked_at timestamptz,
    PRIMARY KEY (generation,agent_id),
    UNIQUE (generation,principal)
);
ALTER TABLE general_colony35.session ADD COLUMN broker_generation bigint
    REFERENCES general_colony35.broker_epoch;
CREATE UNIQUE INDEX one_broker_response ON general_colony35.message(reply_to) WHERE reply_to IS NOT NULL;
CREATE TABLE general_colony35.broker_receipt (
    receipt_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    nonce text UNIQUE NOT NULL CHECK (nonce ~ '^[0-9a-f]{48}$'),
    generation bigint NOT NULL,
    agent_id text NOT NULL,
    session_id uuid NOT NULL,
    action text NOT NULL,
    subject text NOT NULL,
    request_sha256 text NOT NULL CHECK (request_sha256 ~ '^[0-9a-f]{64}$'),
    result_sha256 text NOT NULL CHECK (result_sha256 ~ '^[0-9a-f]{64}$'),
    repeated boolean NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (session_id,agent_id) REFERENCES general_colony35.session(session_id,agent_id),
    FOREIGN KEY (generation,agent_id) REFERENCES general_colony35.broker_member(generation,agent_id)
);
CREATE INDEX broker_receipt_actor ON general_colony35.broker_receipt(agent_id,generation,recorded_at);

DO $protect$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['broker_epoch','broker_member','broker_receipt'] LOOP
        EXECUTE format('ALTER TABLE general_colony35.%I ENABLE ROW LEVEL SECURITY',t);
        EXECUTE format('ALTER TABLE general_colony35.%I FORCE ROW LEVEL SECURITY',t);
        EXECUTE format('REVOKE ALL ON general_colony35.%I FROM PUBLIC',t);
    END LOOP;
    FOREACH t IN ARRAY ARRAY['identity','session','message','ack','broker_epoch','broker_member','broker_receipt'] LOOP
        EXECUTE format('CREATE POLICY broker_read ON general_colony35.%I FOR SELECT TO general35_broker USING (true)',t);
        EXECUTE format('GRANT SELECT ON general_colony35.%I TO general35_broker',t);
    END LOOP;
    FOREACH t IN ARRAY ARRAY['session','message','ack','broker_receipt'] LOOP
        EXECUTE format('CREATE POLICY broker_write ON general_colony35.%I FOR INSERT TO general35_broker WITH CHECK (true)',t);
        EXECUTE format('GRANT INSERT ON general_colony35.%I TO general35_broker',t);
    END LOOP;
END
$protect$;
GRANT USAGE ON SCHEMA general_colony35 TO general35_broker;
GRANT UPDATE(closed_at) ON general_colony35.session TO general35_broker;
CREATE POLICY broker_close ON general_colony35.session FOR UPDATE TO general35_broker
    USING (closed_at IS NULL) WITH CHECK (closed_at IS NOT NULL);
-- SHARE locks require a write-class privilege. RLS allows no UPDATE on either table.
GRANT UPDATE ON general_colony35.broker_epoch, general_colony35.broker_member TO general35_broker;
CREATE POLICY sender_ack ON general_colony35.ack FOR SELECT USING (
    EXISTS (SELECT FROM general_colony35.message m WHERE m.message_id=ack.message_id
            AND m.sender IN (SELECT i.agent_id FROM general_colony35.identity i))
);

-- Only the authenticated host may call this invoker function. The session login
-- has SET rights, never hand it to an agent. No SECURITY DEFINER or SQL payloads.
CREATE FUNCTION general_colony35.dispatch(p jsonb) RETURNS jsonb
LANGUAGE plpgsql SECURITY INVOKER AS $broker$
DECLARE
    a text := p->>'actor';
    role_name text := p->>'role';
    op text := p->>'action';
    s uuid := (p->>'session')::uuid;
    args jsonb := p->'args';
    v jsonb := jsonb_build_object('ref',args->>'value');
    k text := args->>'key';
    prefix text := (p->>'space')||'/';
    ver bigint := (args->>'version')::bigint;
    mid uuid := (args->>'message_id')::uuid;
    parent uuid := (args->>'reply_to')::uuid;
    dest text := args->>'peer';
    gen bigint;
    active_ids text[];
    active_sessions uuid[];
    result jsonb;
    receipt jsonb;
    same_effect boolean := false;
    target text := coalesce(mid::text,k,s::text);
    stamp bigint;
BEGIN
    IF (p->>'space' ~ '^[0-9a-f]{64}$') IS NOT TRUE OR current_database() <> 'general_lab' OR current_user <> 'general35_broker'
       OR current_setting('transaction_isolation') <> 'read committed'
       OR current_setting('search_path') <> 'pg_catalog, pg_temp'
       OR EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND
          (rolsuper OR rolbypassrls OR rolcanlogin OR rolinherit OR rolcreaterole OR rolcreatedb OR rolreplication))
       OR EXISTS (SELECT FROM pg_auth_members WHERE member=current_user::regrole)
       OR (SELECT count(*) FROM pg_class WHERE relnamespace='general_colony35'::regnamespace
           AND relname IN ('identity','session','memory','message','ack','broker_epoch',
                           'broker_member','broker_receipt') AND relkind='r'
           AND relrowsecurity AND relforcerowsecurity) <> 8 THEN
        RAISE EXCEPTION 'Invalid LAB context';
    END IF;
    IF session_user <> 'general35_host'
       OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname=session_user AND rolcanlogin
                   AND NOT (rolinherit OR rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication))
       OR EXISTS (SELECT FROM pg_auth_members am JOIN pg_roles r ON am.roleid=r.oid
           WHERE (am.member=session_user::regrole AND (am.inherit_option OR am.admin_option
                       OR r.rolname NOT LIKE 'general35\_%'))
              OR (r.rolname LIKE 'general35\_%' AND am.member NOT IN
                  (session_user::regrole,(SELECT nspowner FROM pg_namespace WHERE nspname='general_colony35'))))
       OR (SELECT encode(sha256(convert_to(string_agg(concat_ws('|',tablename,policyname,permissive,roles,cmd,qual,with_check),E'\n'
                    ORDER BY tablename COLLATE "C",policyname COLLATE "C"),'UTF8')),'hex')
           FROM pg_policies WHERE schemaname='general_colony35' AND tablename IN
               ('identity','session','memory','message','ack','broker_epoch','broker_member','broker_receipt'))
           IS DISTINCT FROM 'ee6d3d4c7d232de5e5f761c4ef5b73e04984443ca16a60f5715eeb25a2012b62'
    THEN
        RAISE EXCEPTION 'Unsafe host membership or policy drift';
    END IF;
    -- Lock ordering is shared with rotations, revocations and the session close path.
    LOCK TABLE general_colony35.broker_epoch, general_colony35.broker_member IN SHARE MODE;
    SELECT max(generation) INTO gen FROM general_colony35.broker_epoch;
    IF NOT EXISTS (SELECT FROM general_colony35.broker_epoch WHERE generation=gen
                   AND seal=p->>'seal' AND generation=(p->>'generation')::bigint) THEN
        RAISE EXCEPTION 'Inactive manifest';
    END IF;
    SELECT array_agg(m.agent_id) INTO active_ids
      FROM general_colony35.broker_member m JOIN general_colony35.identity i USING(agent_id,principal)
      WHERE m.generation=gen AND m.revoked_at IS NULL AND i.authority='postgres-role';
    IF NOT EXISTS (SELECT FROM general_colony35.broker_member
                    WHERE generation=gen AND agent_id=a AND principal=role_name AND revoked_at IS NULL)
       OR (a=ANY(active_ids)) IS NOT TRUE THEN
        RAISE EXCEPTION 'Inactive identity';
    END IF;
    -- Serialize memory versions and requests even across sessions of one actor.
    PERFORM pg_advisory_xact_lock(hashtextextended('general35/'||a,35));
    IF op <> 'open' THEN
        PERFORM 1 FROM general_colony35.session WHERE session_id=s AND agent_id=a
            AND broker_generation=gen AND closed_at IS NULL FOR UPDATE;
        IF NOT FOUND THEN RAISE EXCEPTION 'Inactive session'; END IF;
    END IF;
    IF op IN ('send','reply') AND (dest=a OR (dest=ANY(active_ids)) IS NOT TRUE) THEN
        RAISE EXCEPTION 'Invalid recipient';
    END IF;
    IF op IN ('read_messages','reply','ack') THEN
        SELECT array_agg(session_id) INTO active_sessions FROM general_colony35.session
          WHERE broker_generation=gen AND agent_id=ANY(active_ids);
    END IF;

    EXECUTE format('SET LOCAL ROLE %I',role_name);
    IF current_user::text IS DISTINCT FROM role_name OR NOT EXISTS
        (SELECT FROM pg_roles WHERE rolname=current_user AND NOT
         (rolsuper OR rolbypassrls OR rolcanlogin OR rolinherit OR rolcreaterole OR rolcreatedb OR rolreplication))
        OR EXISTS (SELECT FROM pg_auth_members WHERE member=current_user::regrole)
        OR NOT EXISTS (SELECT FROM general_colony35.identity WHERE agent_id=a
                       AND authority='postgres-role' AND principal=current_user::text)
        OR (op <> 'open' AND NOT EXISTS (SELECT FROM general_colony35.session WHERE
            session_id=s AND agent_id=a AND closed_at IS NULL AND broker_generation=gen)) THEN
        RAISE EXCEPTION 'Effective role mismatch';
    END IF;
    IF op='read_memory' THEN
        SELECT coalesce(jsonb_agg(jsonb_build_array(substr(memory_key,66),version,payload)
               ORDER BY memory_key,version),'[]') INTO result
        FROM general_colony35.memory WHERE agent_id=a AND starts_with(memory_key,prefix);
    ELSIF op='put_memory' THEN
        IF EXISTS (SELECT FROM general_colony35.memory WHERE agent_id=a AND memory_key=prefix||k
                   AND version=ver AND payload=v) THEN
            same_effect := true;
        ELSE
            IF ver IS DISTINCT FROM (SELECT coalesce(max(version),0)+1 FROM general_colony35.memory
                                     WHERE agent_id=a AND memory_key=prefix||k) THEN
                RAISE EXCEPTION 'Memory version conflict';
            END IF;
            INSERT INTO general_colony35.memory(agent_id,memory_key,version,payload,session_id)
                VALUES(a,prefix||k,ver,v,s);
        END IF;
        result := jsonb_build_object('key',k,'version',ver);
    ELSIF op='read_messages' THEN
        SELECT coalesce(jsonb_agg(jsonb_build_object('message_id',m.message_id,'sender',m.sender,
             'recipient',m.recipient,'reply_to',m.reply_to,'payload',m.payload,
             'acknowledged',ack.message_id IS NOT NULL) ORDER BY m.created_at,m.message_id),'[]') INTO result
        FROM general_colony35.message m LEFT JOIN general_colony35.ack ack USING(message_id)
        WHERE (m.sender=a OR m.recipient=a) AND m.sender=ANY(active_ids)
          AND m.recipient=ANY(active_ids) AND m.sender_session=ANY(active_sessions);
    ELSIF op='reply' THEN
        IF NOT EXISTS (SELECT FROM general_colony35.message WHERE message_id=parent
               AND sender=dest AND recipient=a AND reply_to IS NULL AND sender_session=ANY(active_sessions)) THEN
            RAISE EXCEPTION 'Invalid reply';
        END IF;
    ELSIF op='ack' THEN
        IF NOT EXISTS (SELECT FROM general_colony35.message WHERE message_id=mid AND recipient=a
               AND sender=ANY(active_ids) AND sender_session=ANY(active_sessions)) THEN
            RAISE EXCEPTION 'Invalid acknowledgement';
        END IF;
    END IF;
    SET LOCAL ROLE general35_broker;

    IF op='open' THEN
        -- now() is the start of the transaction. A batch may just have closed a session.
        INSERT INTO general_colony35.session(session_id,agent_id,broker_generation,opened_at)
           VALUES(s,a,gen,clock_timestamp());
        result := to_jsonb(s);
    ELSIF op='close' THEN
        UPDATE general_colony35.session SET closed_at=clock_timestamp()
           WHERE session_id=s AND agent_id=a AND closed_at IS NULL;
        IF NOT FOUND THEN RAISE EXCEPTION 'Inactive session'; END IF;
        result := to_jsonb(s);
    ELSIF op IN ('send','reply') THEN
        IF (op='reply') <> (parent IS NOT NULL) THEN RAISE EXCEPTION 'Invalid correlation'; END IF;
        INSERT INTO general_colony35.message(message_id,sender,recipient,sender_session,reply_to,payload,created_at)
          VALUES(mid,a,dest,s,parent,v,clock_timestamp()) ON CONFLICT DO NOTHING;
        same_effect := NOT FOUND;
        IF same_effect AND NOT EXISTS (SELECT FROM general_colony35.message m
              JOIN general_colony35.session ss ON m.sender_session=ss.session_id
              WHERE m.message_id=mid AND m.sender=a AND m.recipient=dest AND m.payload=v
              AND m.reply_to IS NOT DISTINCT FROM parent AND ss.broker_generation=gen) THEN
            RAISE EXCEPTION 'Message conflict';
        END IF;
        result := to_jsonb(mid);
    ELSIF op='ack' THEN
        INSERT INTO general_colony35.ack(message_id,recipient,recipient_session,acknowledged_at)
          VALUES(mid,a,s,clock_timestamp()) ON CONFLICT DO NOTHING;
        same_effect := NOT FOUND;
        result := to_jsonb(mid);
    ELSIF op='read_receipts' THEN
        SELECT coalesce(jsonb_agg(to_jsonb(r)-'nonce' ORDER BY r.recorded_at,r.receipt_id),'[]') INTO result
          FROM general_colony35.broker_receipt r WHERE agent_id=a AND generation=gen;
    ELSIF op NOT IN ('put_memory','read_memory','read_messages') THEN
        RAISE EXCEPTION 'Unknown operation';
    END IF;
    -- Check time again after waiting on locks. A duplicate nonce aborts all effects.
    stamp := floor(extract(epoch FROM clock_timestamp()));
    IF (stamp >= (p->>'issued')::bigint AND stamp < (p->>'expires')::bigint
        AND (p->>'expires')::bigint - (p->>'issued')::bigint BETWEEN 1 AND 120) IS NOT TRUE THEN
        RAISE EXCEPTION 'Authorization expired';
    END IF;
    INSERT INTO general_colony35.broker_receipt AS rec
        (nonce,generation,agent_id,session_id,action,subject,request_sha256,result_sha256,repeated)
        VALUES (p->>'nonce',gen,a,s,op,target,p->>'request_sha256',
                encode(sha256(convert_to(result::text,'UTF8')),'hex'),same_effect)
        RETURNING to_jsonb(rec)-'nonce' INTO receipt;
    RETURN jsonb_build_object('result_text',result::text,'receipt',receipt);
END
$broker$;
REVOKE ALL ON FUNCTION general_colony35.dispatch(jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION general_colony35.dispatch(jsonb) TO general35_broker;
COMMIT;
