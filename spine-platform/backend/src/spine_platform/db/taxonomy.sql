-- Controlled-vocabulary nodes, for example the K-12 subject list (Phase E, reference model).
-- Operator import only (ADMIN). Tenant-shared, never global. Codes come from the imported file.
-- A duplicate code within one type is refused, never overwritten. Rows are immutable.
-- The legacy global `taxonomy` table is left untouched.

CREATE TABLE tenant_taxonomy_nodes (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  taxonomy_type varchar(60) NOT NULL,
  code varchar(120) NOT NULL,
  name text NOT NULL,
  is_active boolean NOT NULL DEFAULT true,
  created_by uuid NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_tenant_taxonomy_nodes_tenant_id UNIQUE (tenant_id, id),
  CONSTRAINT uq_tenant_taxonomy_nodes_code UNIQUE (tenant_id, taxonomy_type, code),
  CONSTRAINT ck_tenant_taxonomy_nodes_type CHECK (taxonomy_type ~ '^[A-Z][A-Z0-9_]{0,59}$'),
  CONSTRAINT ck_tenant_taxonomy_nodes_code CHECK (char_length(btrim(code)) BETWEEN 1 AND 120),
  CONSTRAINT ck_tenant_taxonomy_nodes_name CHECK (char_length(btrim(name)) BETWEEN 1 AND 500),
  CONSTRAINT fk_tenant_taxonomy_nodes_created_by FOREIGN KEY (tenant_id, created_by)
    REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT
);

CREATE TRIGGER immutable_tenant_taxonomy_node BEFORE UPDATE OR DELETE ON tenant_taxonomy_nodes
  FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();

ALTER TABLE tenant_taxonomy_nodes ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_taxonomy_nodes FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON tenant_taxonomy_nodes FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());

GRANT SELECT, INSERT ON tenant_taxonomy_nodes TO spine_api;
