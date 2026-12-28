-- LAB candidate only. Apply by explicit trusted owner in a disposable database.
-- No live grants, worker API, or migration of V1 history.
BEGIN;
DO $$ BEGIN
    IF current_database() <> 'general_lab' THEN
        RAISE EXCEPTION 'GENERAL_LAB_DATABASE_REQUIRED';
    END IF;
END $$;
CREATE TABLE general_lab_queue.lease_v2 (
    id text NOT NULL REFERENCES general_lab_queue.job(id),
    fence bigint NOT NULL CHECK (fence > 0),
    context jsonb NOT NULL CHECK (jsonb_typeof(context) = 'object'),
    PRIMARY KEY (id, fence),
    UNIQUE (id, context),
    CHECK ((context->>'fence' = fence::text) IS TRUE),
    CHECK ((context->>'lease_nonce' ~ '^[0-9a-f]{64}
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
) IS TRUE),
    CHECK ((context->>'queue_instance' ~ '^[0-9a-f]{64}
    id text PRIMARY KEY REFERENCES general_lab_queue.job(id),
    context jsonb NOT NULL CHECK (jsonb_typeof(context) = 'object'),
    envelope jsonb NOT NULL CHECK (jsonb_typeof(envelope) = 'object'),
    CHECK ((context->>'lease_nonce' ~ '^[0-9a-f]{64}$') IS TRUE),
    CHECK ((context->>'queue_instance' ~ '^[0-9a-f]{64}$') IS TRUE),
    CHECK ((envelope->'frame'->>'domain' = 'general-winbridge-worker-receipt-v2') IS TRUE),
    CHECK ((envelope->'frame'->'context' = context) IS TRUE)
);
CREATE UNIQUE INDEX receipt_v2_nonce
    ON general_lab_queue.receipt_v2 ((context->>'queue_instance'), (context->>'lease_nonce'));
REVOKE ALL ON general_lab_queue.receipt_v2 FROM PUBLIC;
COMMIT;
) IS TRUE)
);
CREATE UNIQUE INDEX lease_v2_nonce
    ON general_lab_queue.lease_v2 ((context->>'queue_instance'), (context->>'lease_nonce'));
REVOKE ALL ON general_lab_queue.lease_v2 FROM PUBLIC;
CREATE TABLE general_lab_queue.receipt_v2 (
    id text PRIMARY KEY REFERENCES general_lab_queue.job(id),
    context jsonb NOT NULL CHECK (jsonb_typeof(context) = 'object'),
    envelope jsonb NOT NULL CHECK (jsonb_typeof(envelope) = 'object'),
    CHECK ((context->>'lease_nonce' ~ '^[0-9a-f]{64}$') IS TRUE),
    CHECK ((context->>'queue_instance' ~ '^[0-9a-f]{64}$') IS TRUE),
    CHECK ((envelope->'frame'->>'domain' = 'general-winbridge-worker-receipt-v2') IS TRUE),
    CHECK ((envelope->'frame'->'context' = context) IS TRUE)
);
CREATE UNIQUE INDEX receipt_v2_nonce
    ON general_lab_queue.receipt_v2 ((context->>'queue_instance'), (context->>'lease_nonce'));
REVOKE ALL ON general_lab_queue.receipt_v2 FROM PUBLIC;
COMMIT;
