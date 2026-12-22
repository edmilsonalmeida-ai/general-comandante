-- GENERAL LAB #35: optional follow-up candidate. Do not apply to live Neon
-- until the existing database role and operational change are independently approved.
BEGIN;

CREATE FUNCTION general_colony35.require_drained_broker_epoch()
RETURNS trigger
LANGUAGE plpgsql VOLATILE SECURITY INVOKER
SET search_path TO pg_catalog, pg_temp
SET row_security TO off
AS $guard$
DECLARE
    active_generation bigint;
BEGIN
    -- Never guess whether a row hidden by forced RLS is absent. Only the
    -- reviewed table owner is eligible, and only with proven full visibility.
    IF current_database() <> 'general_lab'
       OR current_setting('transaction_isolation') <> 'read committed'
       OR NOT EXISTS (
           SELECT 1 FROM pg_class c
           JOIN pg_roles r ON r.oid=c.relowner
           WHERE c.oid=TG_RELID AND r.rolname=current_user
             AND (r.rolsuper OR r.rolbypassrls)
       ) THEN
        RAISE EXCEPTION 'Rotation needs the trusted LAB owner with full row visibility';
    END IF;
    -- INSERT holds ROW EXCLUSIVE on epoch, conflicting with SHARE held by
    -- dispatch. This explicit lock also guards entry through the trigger.
    -- The transaction advisory lock serializes concurrent owner rotations.
    LOCK TABLE general_colony35.broker_epoch IN ROW EXCLUSIVE MODE;
    PERFORM pg_advisory_xact_lock(35, 2401);
    SELECT max(generation) INTO active_generation FROM general_colony35.broker_epoch;
    IF active_generation IS NOT NULL AND NEW.generation <= active_generation THEN
        RAISE EXCEPTION 'Ordinary rotation must advance the LAB generation';
    END IF;
    IF EXISTS (
        SELECT 1
          FROM general_colony35.message AS m
          JOIN general_colony35.session AS s ON s.session_id=m.sender_session
          WHERE s.broker_generation IS NOT NULL
            AND NOT EXISTS (SELECT 1 FROM general_colony35.ack AS a WHERE a.message_id=m.message_id)
    ) THEN
        RAISE EXCEPTION 'Ordinary rotation blocked by pending acknowledgements';
    END IF;
    RETURN NEW;
END
$guard$;

REVOKE ALL ON FUNCTION general_colony35.require_drained_broker_epoch() FROM PUBLIC;
CREATE TRIGGER require_drained_broker_epoch
BEFORE INSERT ON general_colony35.broker_epoch
FOR EACH ROW EXECUTE FUNCTION general_colony35.require_drained_broker_epoch();

COMMIT;
