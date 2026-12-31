-- Crawl results and evidence records (migration 0014). Crawl results are written by the worker.
-- Evidence is provenance only: it never changes Spine content. Both tables are immutable.
CREATE TABLE crawl_results (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  library_source_id uuid NOT NULL,
  requested_by uuid NOT NULL,
  url text NOT NULL,
  status varchar(16) NOT NULL,
  method varchar(32) NOT NULL,
  content text,
  content_sha256 varchar(64),
  error varchar(255),
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_crawl_results_tenant_id UNIQUE (tenant_id, id),
  CONSTRAINT ck_crawl_results_status CHECK (status IN ('READY', 'FAILED')),
  CONSTRAINT ck_crawl_results_ready CHECK (
    (status = 'READY' AND content IS NOT NULL AND content_sha256 ~ '^[0-9a-f]{64}$')
    OR (status = 'FAILED' AND content IS NULL AND error IS NOT NULL)),
  CONSTRAINT fk_crawl_results_source FOREIGN KEY (tenant_id, library_source_id)
    REFERENCES tenant_library_sources (tenant_id, id) ON DELETE RESTRICT,
  CONSTRAINT fk_crawl_results_requested_by FOREIGN KEY (tenant_id, requested_by)
    REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT
);

CREATE TABLE evidence_records (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  spine_id uuid NOT NULL,
  library_source_id uuid NOT NULL,
  crawl_result_id uuid,
  excerpt text NOT NULL,
  locator varchar(512) NOT NULL DEFAULT '',
  created_by uuid NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_evidence_excerpt CHECK (char_length(excerpt) BETWEEN 1 AND 2000),
  CONSTRAINT fk_evidence_spine FOREIGN KEY (tenant_id, spine_id)
    REFERENCES spines (tenant_id, id) ON DELETE CASCADE,
  CONSTRAINT fk_evidence_source FOREIGN KEY (tenant_id, library_source_id)
    REFERENCES tenant_library_sources (tenant_id, id) ON DELETE RESTRICT,
  CONSTRAINT fk_evidence_crawl FOREIGN KEY (tenant_id, crawl_result_id)
    REFERENCES crawl_results (tenant_id, id) ON DELETE RESTRICT,
  CONSTRAINT fk_evidence_created_by FOREIGN KEY (tenant_id, created_by)
    REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT
);

CREATE TRIGGER immutable_crawl_results BEFORE UPDATE OR DELETE ON crawl_results
  FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();
CREATE TRIGGER immutable_evidence_records BEFORE UPDATE OR DELETE ON evidence_records
  FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();

ALTER TABLE crawl_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE crawl_results FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON crawl_results FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());
ALTER TABLE evidence_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence_records FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON evidence_records FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());

GRANT SELECT, INSERT ON crawl_results TO spine_api;
GRANT INSERT ON crawl_results TO spine_worker;
GRANT SELECT, INSERT ON evidence_records TO spine_api;
GRANT INSERT ON audit_events TO spine_api;
