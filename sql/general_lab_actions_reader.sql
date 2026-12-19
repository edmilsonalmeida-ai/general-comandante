-- GENERAL LAB, role remains NOLOGIN until credential is enrolled securely. Apply as one transaction.
BEGIN;
DO $guard$
BEGIN
 IF current_database() <> 'general_lab' THEN RAISE EXCEPTION 'wrong database'; END IF;
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='general_ci_probe' AND
     (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)) THEN
   RAISE EXCEPTION 'existing role not quarantined';
 END IF;
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='general_ci_probe') THEN
   CREATE ROLE general_ci_probe NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
 END IF;
 IF EXISTS (SELECT 1 FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname='general_ci_probe'))
 THEN RAISE EXCEPTION 'CI role inherits another role'; END IF;
END $guard$;

CREATE OR REPLACE VIEW public.general_ci_checkpoint_probe AS
 SELECT state, provider_calls, cost_microusd
 FROM public.lab_recovery WHERE mission_id='LAB-PERSIST-001';

REVOKE ALL ON public.general_ci_checkpoint_probe FROM PUBLIC;

GRANT CONNECT ON DATABASE general_lab TO general_ci_probe;

GRANT USAGE ON SCHEMA public TO general_ci_probe;

GRANT SELECT ON public.general_ci_checkpoint_probe TO general_ci_probe;

ALTER ROLE general_ci_probe IN DATABASE general_lab SET default_transaction_read_only = on;

DO $guard$
BEGIN
 IF NOT has_table_privilege('general_ci_probe','public.general_ci_checkpoint_probe','SELECT')
 OR has_table_privilege('general_ci_probe','public.general_ci_checkpoint_probe','INSERT,UPDATE,DELETE,TRUNCATE')
 OR has_table_privilege('general_ci_probe','public.lab_checkpoint','SELECT,INSERT,UPDATE,DELETE,TRUNCATE')
 OR has_table_privilege('general_ci_probe','public.lab_receipt','SELECT,INSERT,UPDATE,DELETE,TRUNCATE')
 OR has_table_privilege('general_ci_probe','public.lab_recovery','SELECT,INSERT,UPDATE,DELETE,TRUNCATE')
 OR has_schema_privilege('general_ci_probe','public','CREATE')
 THEN RAISE EXCEPTION 'CI role privilege check failed'; END IF;
END $guard$;
COMMIT;
