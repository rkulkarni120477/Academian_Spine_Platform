-- Phase E durable PostgreSQL job queue (replaces the SQS requirement; see DECISIONS-LOG).
-- Tenant rows use forced RLS. API may enqueue; worker may only claim/update through the
-- guarded function below. Workers never insert, delete or read other tenants directly.

CREATE TABLE job_queue (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  kind text NOT NULL CHECK (kind IN ('CRAWL_SOURCE')),
  status text NOT NULL CHECK (status IN ('QUEUED','RUNNING','SUCCEEDED','FAILED')),
  payload jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (pg_column_size(payload) <= 8192),
  result jsonb CHECK (result IS NULL OR pg_column_size(result) <= 8192),
  idempotency_key text NOT NULL CHECK (length(idempotency_key) BETWEEN 1 AND 128),
  attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  max_attempts integer NOT NULL DEFAULT 5 CHECK (max_attempts BETWEEN 1 AND 10),
  run_after timestamptz NOT NULL DEFAULT now(),
  lease_owner text CHECK (lease_owner IS NULL OR length(lease_owner) BETWEEN 1 AND 128),
  lease_expires_at timestamptz,
  last_error text CHECK (last_error IS NULL OR length(last_error) <= 200),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_job_queue_idempotency UNIQUE (tenant_id, idempotency_key),
  CONSTRAINT ck_job_queue_lease CHECK (
    (status = 'RUNNING') = (lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)
  ),
  CONSTRAINT ck_job_queue_result CHECK (status = 'SUCCEEDED' OR result IS NULL)
);

CREATE INDEX ix_job_queue_claimable ON job_queue (run_after)
  WHERE status IN ('QUEUED','RUNNING');

ALTER TABLE job_queue ENABLE ROW LEVEL SECURITY;
ALTER TABLE job_queue FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON job_queue FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());
-- The claim function runs as the schema owner so it can see due jobs across tenants.
CREATE POLICY job_queue_claim_definer ON job_queue TO spine_schema_owner
  USING (true) WITH CHECK (true);

GRANT SELECT, INSERT ON job_queue TO spine_api;
GRANT SELECT, UPDATE ON job_queue TO spine_worker;

CREATE FUNCTION claim_next_job(p_owner text, p_lease_seconds integer)
RETURNS SETOF job_queue
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
  IF p_owner IS NULL OR length(p_owner) NOT BETWEEN 1 AND 128
     OR p_lease_seconds IS NULL OR p_lease_seconds NOT BETWEEN 30 AND 3600 THEN
    RAISE EXCEPTION 'invalid job claim' USING ERRCODE = '22023';
  END IF;

  -- Stale claims that already used every attempt are terminal, never reclaimed.
  UPDATE job_queue SET status = 'FAILED', lease_owner = NULL, lease_expires_at = NULL,
         last_error = 'lease expired after final attempt', updated_at = now()
   WHERE status = 'RUNNING' AND lease_expires_at <= now() AND attempts >= max_attempts;

  RETURN QUERY
  UPDATE job_queue j SET status = 'RUNNING', attempts = j.attempts + 1, lease_owner = p_owner,
         lease_expires_at = now() + make_interval(secs => p_lease_seconds), updated_at = now()
   WHERE j.id = (
     SELECT q.id FROM job_queue q
      WHERE (q.status = 'QUEUED' AND q.run_after <= now())
         OR (q.status = 'RUNNING' AND q.lease_expires_at <= now())
      ORDER BY q.run_after
      FOR UPDATE SKIP LOCKED
      LIMIT 1)
  RETURNING j.*;
END $$;

REVOKE ALL ON FUNCTION claim_next_job(text, integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION claim_next_job(text, integer) TO spine_worker;
