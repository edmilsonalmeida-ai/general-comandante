-- GENERAL #35 LAB candidate. Install only on an empty broker with the
-- reviewed rotation guard. No policy/grant changes to existing tables.
-- Quarantine is evidence, NOT an ACK and NOT an override of the drain guard.
BEGIN;
SET LOCAL search_path TO pg_catalog, pg_temp;
SET LOCAL row_security TO off;
LOCK TABLE general_colony35.broker_epoch, general_colony35.broker_member IN SHARE ROW EXCLUSIVE MODE;
DO $check$
BEGIN
    IF current_database() <> 'general_lab'
       OR EXISTS (SELECT FROM general_colony35.broker_epoch)
       OR EXISTS (SELECT FROM general_colony35.broker_receipt)
       OR NOT EXISTS (SELECT FROM pg_trigger
           WHERE tgrelid='general_colony35.broker_epoch'::regclass
             AND tgname='require_drained_broker_epoch' AND tgenabled='O')
       OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname=current_user
                       AND (rolsuper OR rolbypassrls))
       OR EXISTS (SELECT FROM pg_class WHERE oid IN
          ('general_colony35.broker_epoch'::regclass,'general_colony35.broker_member'::regclass)
          AND relowner <> current_user::regrole) THEN
        RAISE EXCEPTION 'Expected empty guarded LAB broker and trusted owner';
    END IF;
END
$check$;

CREATE TABLE general_colony35.rotation_receipt_seal (
    generation bigint PRIMARY KEY,
    next_generation bigint NOT NULL CHECK (next_generation > generation),
    receipt_count bigint NOT NULL CHECK (receipt_count >= 0),
    receipt_digest text NOT NULL CHECK (receipt_digest ~ '^[0-9a-f]{64}$'),
    captured_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE general_colony35.revocation_quarantine (
    generation bigint NOT NULL,
    agent_id text NOT NULL,
    message_id uuid NOT NULL,
    observed_revocation timestamptz NOT NULL,
    captured_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (generation, agent_id, message_id)
);
ALTER TABLE general_colony35.rotation_receipt_seal ENABLE ROW LEVEL SECURITY;
ALTER TABLE general_colony35.rotation_receipt_seal FORCE ROW LEVEL SECURITY;
ALTER TABLE general_colony35.revocation_quarantine ENABLE ROW LEVEL SECURITY;
ALTER TABLE general_colony35.revocation_quarantine FORCE ROW LEVEL SECURITY;
REVOKE ALL ON general_colony35.rotation_receipt_seal, general_colony35.revocation_quarantine FROM PUBLIC;

CREATE FUNCTION general_colony35.capture_rotation_receipt_seal()
RETURNS trigger LANGUAGE plpgsql VOLATILE SECURITY INVOKER
SET search_path TO pg_catalog, pg_temp
SET row_security TO off
AS $seal$
DECLARE prior bigint;
BEGIN
    IF current_database() <> 'general_lab'
       OR current_setting('transaction_isolation') <> 'read committed'
       OR NOT EXISTS (SELECT FROM pg_class c JOIN pg_roles r ON c.relowner=r.oid
                      WHERE c.oid=TG_RELID AND r.rolname=current_user
                      AND (r.rolsuper OR r.rolbypassrls)) THEN
        RAISE EXCEPTION 'Trusted rotation owner required';
    END IF;
    -- Same ordering as dispatch; existing drain guard executes first.
    PERFORM pg_advisory_xact_lock(35, 2401);
    LOCK TABLE general_colony35.broker_member IN SHARE MODE;
    SELECT max(generation) INTO prior FROM general_colony35.broker_epoch;
    IF prior IS NOT NULL THEN
        INSERT INTO general_colony35.rotation_receipt_seal
            (generation,next_generation,receipt_count,receipt_digest)
        SELECT prior,NEW.generation,count(*),
            encode(sha256(convert_to(coalesce(string_agg(
                encode(sha256(convert_to(to_jsonb(r)::text,'UTF8')),'hex'),
                '' ORDER BY r.receipt_id),''),'UTF8')),'hex')
        FROM general_colony35.broker_receipt r WHERE r.generation=prior;
    END IF;
    RETURN NEW;
END
$seal$;
REVOKE ALL ON FUNCTION general_colony35.capture_rotation_receipt_seal() FROM PUBLIC;
CREATE TRIGGER zz_capture_rotation_receipt_seal
BEFORE INSERT ON general_colony35.broker_epoch
FOR EACH ROW EXECUTE FUNCTION general_colony35.capture_rotation_receipt_seal();

CREATE FUNCTION general_colony35.capture_revocation_quarantine()
RETURNS trigger LANGUAGE plpgsql VOLATILE SECURITY INVOKER
SET search_path TO pg_catalog, pg_temp
SET row_security TO off
AS $quarantine$
BEGIN
    IF current_database() <> 'general_lab'
       OR current_setting('transaction_isolation') <> 'read committed'
       OR NOT EXISTS (SELECT FROM pg_class c JOIN pg_roles r ON c.relowner=r.oid
                      WHERE c.oid=TG_RELID AND r.rolname=current_user
                      AND (r.rolsuper OR r.rolbypassrls)) THEN
        RAISE EXCEPTION 'Trusted revocation owner required';
    END IF;
    -- The member update conflicts with dispatch SHARE locks. Do not take an
    -- epoch lock here (reverse ordering). Capture pending effects, never replay.
    INSERT INTO general_colony35.revocation_quarantine
        (generation,agent_id,message_id,observed_revocation)
    SELECT NEW.generation,NEW.agent_id,m.message_id,NEW.revoked_at
      FROM general_colony35.message m JOIN general_colony35.session s ON s.session_id=m.sender_session
     WHERE s.broker_generation=NEW.generation
       AND (m.sender=NEW.agent_id OR m.recipient=NEW.agent_id)
       AND NOT EXISTS (SELECT FROM general_colony35.ack a WHERE a.message_id=m.message_id)
    ON CONFLICT DO NOTHING;
    RETURN NEW;
END
$quarantine$;
REVOKE ALL ON FUNCTION general_colony35.capture_revocation_quarantine() FROM PUBLIC;
CREATE TRIGGER capture_revocation_quarantine
AFTER UPDATE OF revoked_at ON general_colony35.broker_member
FOR EACH ROW WHEN (OLD.revoked_at IS NULL AND NEW.revoked_at IS NOT NULL)
EXECUTE FUNCTION general_colony35.capture_revocation_quarantine();
COMMIT;
