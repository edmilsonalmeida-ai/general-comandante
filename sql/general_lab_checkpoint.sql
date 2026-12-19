-- LAB only. No provider dispatch or financial authorization.
CREATE TABLE IF NOT EXISTS lab_checkpoint (
 mission_id text PRIMARY KEY,
 digest text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
 state text NOT NULL CHECK (state IN ('QUEUED','COMPLETED','NEEDS_RECONCILIATION')),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS lab_receipt (
 mission_id text PRIMARY KEY REFERENCES lab_checkpoint(mission_id),
 provider_calls integer NOT NULL CHECK (provider_calls = 0),
 cost_microusd bigint NOT NULL CHECK (cost_microusd = 0),
 created_at timestamptz NOT NULL DEFAULT now()
);
-- Recovery is read-only: never dispatch a provider from this view.
CREATE OR REPLACE VIEW lab_recovery AS
 SELECT c.mission_id,c.digest,c.state,r.provider_calls,r.cost_microusd
 FROM lab_checkpoint c LEFT JOIN lab_receipt r USING(mission_id);
