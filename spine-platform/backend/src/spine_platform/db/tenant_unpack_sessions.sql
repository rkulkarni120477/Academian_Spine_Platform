-- MCP unpack cursors (migration 0027). One open cursor per spine. The API role opens, reads and
-- aborts cursors. Cursors are never deleted, and the worker and approver roles have no access.
CREATE TABLE tenant_unpack_sessions (
  id uuid NOT NULL,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  spine_id uuid NOT NULL,
  version_id uuid NOT NULL,
  user_id uuid NOT NULL,
  subject varchar(255),
  status varchar(16) NOT NULL,
  source_row_ids jsonb NOT NULL,
  next_index integer NOT NULL DEFAULT 0,
  open_batch_id uuid,
  content_revision integer NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id),
  CONSTRAINT uq_tenant_unpack_sessions_tenant_id UNIQUE (tenant_id, id),
  CONSTRAINT fk_tenant_unpack_sessions_spine FOREIGN KEY (tenant_id, spine_id)
    REFERENCES spines (tenant_id, id) ON DELETE RESTRICT,
  CONSTRAINT fk_tenant_unpack_sessions_version FOREIGN KEY (tenant_id, version_id)
    REFERENCES spine_versions (tenant_id, id) ON DELETE RESTRICT,
  CONSTRAINT fk_tenant_unpack_sessions_user FOREIGN KEY (tenant_id, user_id)
    REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT,
  CONSTRAINT ck_tenant_unpack_sessions_status CHECK (status IN ('open', 'completed', 'aborted')),
  CONSTRAINT ck_tenant_unpack_sessions_index CHECK (next_index >= 0)
);
CREATE UNIQUE INDEX uq_tenant_unpack_sessions_one_open ON tenant_unpack_sessions (tenant_id, spine_id)
  WHERE status = 'open';
ALTER TABLE tenant_unpack_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_unpack_sessions FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON tenant_unpack_sessions FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());
REVOKE ALL ON tenant_unpack_sessions FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE ON tenant_unpack_sessions TO spine_api;
