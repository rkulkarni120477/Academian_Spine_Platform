-- Tenant-shared source library and Spine bindings (migration 0008, reference model).
-- New tables with new names. The legacy library tables (library_sources,
-- library_source_revisions, spine_library_bindings) are left untouched.

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'library_source_type') THEN
    CREATE TYPE library_source_type AS ENUM ('TEXT', 'URL');
  END IF;
END $$;

CREATE TABLE tenant_library_sources (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  title varchar(255) NOT NULL,
  source_type library_source_type NOT NULL,
  source_url text,
  content text NOT NULL,
  content_sha256 varchar(64) NOT NULL,
  created_by uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_tenant_library_sources_tenant_id UNIQUE (tenant_id, id),
  CONSTRAINT ck_tenant_library_sources_title CHECK (char_length(title) BETWEEN 1 AND 255),
  CONSTRAINT ck_tenant_library_sources_sha256 CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
  CONSTRAINT ck_tenant_library_sources_url CHECK ((source_type = 'URL') = (source_url IS NOT NULL))
);

CREATE TABLE spine_source_bindings (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL,
  spine_id uuid NOT NULL,
  library_source_id uuid NOT NULL,
  bound_by uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_spine_source_binding UNIQUE (spine_id, library_source_id),
  CONSTRAINT fk_spine_source_bindings_spine FOREIGN KEY (tenant_id, spine_id)
    REFERENCES spines (tenant_id, id) ON DELETE CASCADE,
  CONSTRAINT fk_spine_source_bindings_source FOREIGN KEY (tenant_id, library_source_id)
    REFERENCES tenant_library_sources (tenant_id, id) ON DELETE RESTRICT
);

-- Library entries are immutable: no UPDATE or DELETE grant is given to any runtime role.
ALTER TABLE tenant_library_sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_library_sources FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON tenant_library_sources FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());

ALTER TABLE spine_source_bindings ENABLE ROW LEVEL SECURITY;
ALTER TABLE spine_source_bindings FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON spine_source_bindings FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());

GRANT SELECT, INSERT ON tenant_library_sources TO spine_api;
GRANT SELECT, INSERT ON spine_source_bindings TO spine_api;
