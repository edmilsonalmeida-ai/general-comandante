-- LAB candidate only. Apply by explicit trusted owner in a disposable database.
-- No live grants, worker API, or migration of V1 history.
BEGIN;
DO $$ BEGIN
    IF current_database() <> 'general_lab' THEN
        RAISE EXCEPTION 'GENERAL_LAB_DATABASE_REQUIRED';
    END IF;
END $$;
-- Empty by default. A different provisioning step pins the public identity
-- in the disposable fixture. The runtime cannot enroll or replace a worker.
CREATE TABLE general_lab_queue.executor_pin_v2 (
    host text NOT NULL CHECK (host ~ '^[a-z0-9][a-z0-9-]{0,63}$'),
    worker text NOT NULL UNIQUE CHECK (worker ~ '^lab-[a-z0-9][a-z0-9-]{0,59}$'),
    epoch text NOT NULL CHECK (epoch ~ '^[a-z0-9][a-z0-9-]{0,63}$'),
    seal text NOT NULL CHECK (seal ~ '^[0-9a-f]{64}$'),
    queue_instance text NOT NULL CHECK (queue_instance ~ '^[0-9a-f]{64}$'),
    generation bigint NOT NULL CHECK (generation>0),
    public_key bytea NOT NULL UNIQUE CHECK (octet_length(public_key)=32),
    active boolean NOT NULL DEFAULT false,
    PRIMARY KEY (host,worker)
);
REVOKE ALL ON general_lab_queue.executor_pin_v2 FROM PUBLIC;
CREATE TABLE general_lab_queue.lease_v2 (
    id text NOT NULL REFERENCES general_lab_queue.job(id),
    fence bigint NOT NULL CHECK (fence > 0),
    context jsonb NOT NULL CHECK (jsonb_typeof(context) = 'object'),
    proof bytea NOT NULL CHECK (octet_length(proof)=64),
    PRIMARY KEY (id, fence),
    UNIQUE (id, context),
    CHECK ((context->>'fence' = fence::text) IS TRUE),
    CHECK ((context->>'lease_nonce' ~ '^[0-9a-f]{64}$') IS TRUE),
    CHECK ((context->>'queue_instance' ~ '^[0-9a-f]{64}$') IS TRUE)
);
CREATE UNIQUE INDEX lease_v2_nonce
    ON general_lab_queue.lease_v2 ((context->>'queue_instance'), (context->>'lease_nonce'));
REVOKE ALL ON general_lab_queue.lease_v2 FROM PUBLIC;
CREATE TABLE general_lab_queue.receipt_v2 (
    id text PRIMARY KEY REFERENCES general_lab_queue.job(id),
    context jsonb NOT NULL CHECK (jsonb_typeof(context) = 'object'),
    envelope jsonb NOT NULL CHECK (jsonb_typeof(envelope) = 'object'),
    FOREIGN KEY (id, context) REFERENCES general_lab_queue.lease_v2(id, context),
    CHECK ((context->>'lease_nonce' ~ '^[0-9a-f]{64}$') IS TRUE),
    CHECK ((context->>'queue_instance' ~ '^[0-9a-f]{64}$') IS TRUE),
    CHECK ((envelope->'frame'->>'domain' = 'general-winbridge-worker-receipt-v2') IS TRUE),
    CHECK ((envelope->'frame'->'context' = context) IS TRUE)
);
CREATE UNIQUE INDEX receipt_v2_nonce
    ON general_lab_queue.receipt_v2 ((context->>'queue_instance'), (context->>'lease_nonce'));
REVOKE ALL ON general_lab_queue.receipt_v2 FROM PUBLIC;
COMMIT;
