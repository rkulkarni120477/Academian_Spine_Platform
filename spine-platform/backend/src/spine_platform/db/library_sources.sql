-- Tenant-shared source library and Spine bindings (migration 0008).
-- Replaces the legacy crawl-revision library tables, which no code path uses.
-- Refuses to run if the legacy tables hold rows, so no data is dropped silently.

DO $$
BEGIN
  IF to_regclass('library_sources') IS NOT NULL AND EXISTS (SELECT 1 FROM library_sources) THEN
    RAISE EXCEPTION 'legacy library_sources has rows; migrate them before running 0008';
  END IF;
  IF to_regclass('spine_library_bindings') IS NOT NULL AND EXISTS (SELECT 1 FROM spine_library_bindings) THEN
    RAISE EXCEPTION 'legacy spine_library_bindings has rows; migrate them before running 0008';
  END IF;
  IF to_regclass('library_source_revisions') IS NOT NULL AND EXISTS (SELECT 1 FROM library_source_revisions) THEN
    RAISE EXCEPTION 'legacy library_source_revisions has rows; migrate them before running 0008';
  END IF;
END $$;

DROP TABLE IF EXISTS spine_library_bindings;
DROP TABLE IF EXISTS library_source_revisions;
DROP TABLE IF EXISTS library_sources;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'uq_spines_tenant_id' AND conrelid = 'spines'::regclass
  ) THEN
    ALTER TABLE spines ADD CONSTRAINT uq_spines_tenant_id UNIQUE (tenant_id, id);
  END IF;
END $$;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'library_source_type') THEN
    CREATE TYPE library_source_type AS ENUM ('TEXT', 'URL');
  END IF;
END $$;

CREATE TABLE library_sources (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  title varchar(255) NOT NULL,
  source_type library_source_type NOT NULL,
  source_url text,
  content text NOT NULL,
  content_sha256 varchar(64) NOT NULL,
  created_by uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_library_sources_tenant_id UNIQUE (tenant_id, id),
  CONSTRAINT ck_library_sources_title CHECK (char_length(title) BETWEEN 1 AND 255),
  CONSTRAINT ck_library_sources_sha256 CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
  CONSTRAINT ck_library_sources_url CHECK ((source_type = 'URL') = (source_url IS NOT NULL))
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
    REFERENCES library_sources (tenant_id, id) ON DELETE RESTRICT
);

-- Library entries are immutable: no UPDATE or DELETE grant is given to any runtime role.
ALTER TABLE library_sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE library_sources FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON library_sources FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());

ALTER TABLE spine_source_bindings ENABLE ROW LEVEL SECURITY;
ALTER TABLE spine_source_bindings FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON spine_source_bindings FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());

GRANT SELECT, INSERT ON library_sources TO spine_api;
GRANT SELECT, INSERT ON spine_source_bindings TO spine_api;
