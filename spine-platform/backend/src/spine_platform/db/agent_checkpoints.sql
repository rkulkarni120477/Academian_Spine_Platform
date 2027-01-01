-- Tenant-aware LangGraph checkpoints (migration 0023). The application owns these tables; no
-- provider-created checkpoint tables are used. Rows are append-only and protected by RLS.
CREATE TABLE agent_checkpoints (
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  thread_id varchar(200) NOT NULL,
  checkpoint_ns varchar(200) NOT NULL DEFAULT '',
  checkpoint_id varchar(200) NOT NULL,
  parent_checkpoint_id varchar(200),
  checkpoint_type varchar(40) NOT NULL,
  checkpoint_blob bytea NOT NULL,
  metadata_type varchar(40) NOT NULL,
  metadata_blob bytea NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, thread_id, checkpoint_ns, checkpoint_id),
  CONSTRAINT ck_agent_checkpoints_thread CHECK (char_length(btrim(thread_id)) BETWEEN 1 AND 200)
);
CREATE TABLE agent_checkpoint_writes (
  tenant_id uuid NOT NULL,
  thread_id varchar(200) NOT NULL,
  checkpoint_ns varchar(200) NOT NULL DEFAULT '',
  checkpoint_id varchar(200) NOT NULL,
  task_id varchar(200) NOT NULL,
  write_idx integer NOT NULL,
  channel varchar(200) NOT NULL,
  value_type varchar(40) NOT NULL,
  value_blob bytea NOT NULL,
  PRIMARY KEY (tenant_id, thread_id, checkpoint_ns, checkpoint_id, task_id, write_idx),
  CONSTRAINT fk_agent_checkpoint_writes FOREIGN KEY
    (tenant_id, thread_id, checkpoint_ns, checkpoint_id)
    REFERENCES agent_checkpoints (tenant_id, thread_id, checkpoint_ns, checkpoint_id)
    ON DELETE RESTRICT
);
ALTER TABLE agent_checkpoints ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_checkpoints FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON agent_checkpoints FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());
ALTER TABLE agent_checkpoint_writes ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_checkpoint_writes FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON agent_checkpoint_writes FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());
CREATE TRIGGER immutable_agent_checkpoints BEFORE UPDATE OR DELETE ON agent_checkpoints
  FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();
CREATE TRIGGER immutable_agent_checkpoint_writes BEFORE UPDATE OR DELETE ON agent_checkpoint_writes
  FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();
-- The worker runs the agent and reads the records it needs to propose. It cannot update or
-- delete checkpoints, and it has no approval or spine-row write privilege.
GRANT SELECT, INSERT ON agent_checkpoints, agent_checkpoint_writes TO spine_worker;
GRANT SELECT ON concepts, tenant_catalog_versions, tenant_catalog_items, spine_rows TO spine_worker;
