-- First GENERAL LAB transfer only. Operator substitutes the reviewed SHA.
-- No grants on general_colony35, no executable, no agent privileges.
DO $intake$
BEGIN
  SET LOCAL search_path TO pg_catalog, pg_temp;
  SET LOCAL lock_timeout TO '3s';
  IF current_database()<>'general_lab' OR current_user<>session_user OR
     NOT EXISTS (SELECT FROM pg_namespace n JOIN pg_roles r ON n.nspowner=r.oid
       WHERE n.nspname='general_colony35' AND r.rolname=current_user AND (r.rolbypassrls OR r.rolsuper))
     OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname='general35_host' AND rolcanlogin AND NOT
        (rolinherit OR rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication))
     OR EXISTS (SELECT FROM general_colony35.identity) OR EXISTS (SELECT FROM general_colony35.broker_epoch)
     OR clock_timestamp() >= timestamptz '2026-12-25 15:45:00+00'
     OR '__REVIEWED_SHA__' !~ '^[a-f0-9]{40}$' THEN
    RAISE EXCEPTION 'intake_denied';
  END IF;
  CREATE SCHEMA general35_intake;
  REVOKE ALL ON SCHEMA general35_intake FROM PUBLIC;
  CREATE TABLE general35_intake.sealed_record(
    singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
    run_id bigint NOT NULL CHECK(run_id>0),
    source_sha text NOT NULL CHECK(source_sha='__REVIEWED_SHA__'),
    ciphertext bytea NOT NULL CHECK(octet_length(ciphertext)=1436),
    received_at timestamptz NOT NULL DEFAULT clock_timestamp()
  );
  ALTER TABLE general35_intake.sealed_record ENABLE ROW LEVEL SECURITY;
  ALTER TABLE general35_intake.sealed_record FORCE ROW LEVEL SECURITY;
  REVOKE ALL ON general35_intake.sealed_record FROM PUBLIC;
  CREATE POLICY one_deposit ON general35_intake.sealed_record FOR INSERT TO general35_host
    WITH CHECK(current_user='general35_host' AND session_user=current_user
               AND clock_timestamp()<timestamptz '2026-12-25 15:45:00+00');
  GRANT USAGE ON SCHEMA general35_intake TO general35_host;
  GRANT INSERT (run_id,source_sha,ciphertext) ON general35_intake.sealed_record TO general35_host;
  IF has_table_privilege('general35_host','general35_intake.sealed_record','SELECT,UPDATE,DELETE,TRUNCATE')
     OR has_any_column_privilege('general35_host','general35_intake.sealed_record','SELECT,UPDATE')
     OR EXISTS (SELECT FROM pg_roles WHERE left(rolname,10)='general35_' AND rolname<>'general35_host'
         AND has_any_column_privilege(oid,'general35_intake.sealed_record','SELECT,UPDATE,INSERT')) THEN
    RAISE EXCEPTION 'intake_privileges';
  END IF;
END $intake$;
