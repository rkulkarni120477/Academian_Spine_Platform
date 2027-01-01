-- Reference library list fields on the tenant library table (migration 0036).
-- Additive only. Existing TEXT/URL rows get the defaults below. Crawling is not
-- built yet, so crawl_status stays DRAFT and item_count stays NULL until it is.
-- Legacy library tables are not touched.

-- The legacy schema already defines this type. Create it only when it is missing.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'library_source_category') THEN
    CREATE TYPE library_source_category AS ENUM ('STATE_STANDARD', 'ADVANCE_CTE', 'CERTIFICATE');
  END IF;
END $$;

ALTER TABLE tenant_library_sources
  ADD COLUMN category library_source_category,
  ADD COLUMN name varchar(255),
  ADD COLUMN description text,
  ADD COLUMN source_key varchar(120),
  ADD COLUMN state_code varchar(2),
  ADD COLUMN normalized_url text,
  ADD COLUMN original_filename varchar(255),
  ADD COLUMN content_type varchar(120),
  ADD COLUMN size_bytes integer,
  ADD COLUMN s3_key text,
  ADD COLUMN crawl_status varchar(32) NOT NULL DEFAULT 'DRAFT',
  ADD COLUMN is_active boolean NOT NULL DEFAULT true,
  ADD COLUMN latest_revision_number integer NOT NULL DEFAULT 0,
  ADD COLUMN successful_revision_id uuid,
  ADD COLUMN successful_focus_text text,
  ADD COLUMN item_count integer,
  ADD COLUMN error_detail text,
  ADD COLUMN crawled_at timestamptz,
  ADD COLUMN metadata_json jsonb NOT NULL DEFAULT '{}'::jsonb,
  ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now(),
  ADD CONSTRAINT ck_tenant_library_sources_crawl_status CHECK (
    crawl_status IN ('DRAFT','PENDING','QUEUED','CRAWLING','COMPLETED','PARTIALLY_COMPLETED','FAILED')
  ),
  ADD CONSTRAINT ck_tenant_library_sources_metadata_object CHECK (jsonb_typeof(metadata_json) = 'object'),
  ADD CONSTRAINT ck_tenant_library_sources_state_code CHECK (state_code IS NULL OR state_code ~ '^[A-Z]{2}$');

UPDATE tenant_library_sources SET name = title, normalized_url = source_url WHERE name IS NULL;

ALTER TABLE tenant_library_sources ALTER COLUMN name SET NOT NULL;
