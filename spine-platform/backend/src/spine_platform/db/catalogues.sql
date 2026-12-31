-- Catalogue versions and items, and concept alignments (Phase E, reference model).
-- The legacy global catalogue tables are replaced: they are empty and no reference route uses
-- them. The drop refuses to run if any has rows. Catalogue versions start DRAFT and are
-- activated once by an ADMIN; catalogue items and alignments follow the same rules as
-- USMO entries and concepts.

DO $$
BEGIN
  IF (SELECT count(*) FROM catalog_versions) + (SELECT count(*) FROM catalog_items)
     + (SELECT count(*) FROM concept_alignments) + (SELECT count(*) FROM catalogs)
     + (SELECT count(*) FROM catalog_import_jobs) + (SELECT count(*) FROM catalog_import_issues)
     + (SELECT count(*) FROM catalog_source_artifacts) > 0 THEN
    RAISE EXCEPTION 'legacy catalogue tables contain rows; a reviewed migration plan is required';
  END IF;
END $$;

DROP TABLE concept_alignments, catalog_import_issues, catalog_import_jobs,
  catalog_source_artifacts, catalog_items, catalog_versions, catalogs;

CREATE TABLE catalog_versions (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  catalog_key varchar(120) NOT NULL,
  version_label varchar(120) NOT NULL,
  status varchar(20) NOT NULL DEFAULT 'DRAFT',
  created_by uuid NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  activated_at timestamptz,
  CONSTRAINT uq_catalog_versions_tenant_id UNIQUE (tenant_id, id),
  CONSTRAINT uq_catalog_versions_label UNIQUE (tenant_id, catalog_key, version_label),
  CONSTRAINT ck_catalog_versions_status CHECK (status IN ('DRAFT', 'ACTIVE')),
  CONSTRAINT ck_catalog_versions_activated CHECK (
    (status = 'DRAFT' AND activated_at IS NULL) OR (status = 'ACTIVE' AND activated_at IS NOT NULL)),
  CONSTRAINT fk_catalog_versions_created_by FOREIGN KEY (tenant_id, created_by)
    REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT
);

CREATE TABLE catalog_items (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  catalog_version_id uuid NOT NULL,
  external_id varchar(255) NOT NULL,
  title text NOT NULL,
  uri text,
  CONSTRAINT uq_catalog_items_tenant_id UNIQUE (tenant_id, id),
  CONSTRAINT uq_catalog_items_version_external UNIQUE (catalog_version_id, external_id),
  CONSTRAINT ck_catalog_items_external CHECK (char_length(btrim(external_id)) BETWEEN 1 AND 255),
  CONSTRAINT ck_catalog_items_uri CHECK (uri IS NULL OR uri ~* '^https?://'),
  CONSTRAINT fk_catalog_items_version FOREIGN KEY (tenant_id, catalog_version_id)
    REFERENCES catalog_versions (tenant_id, id) ON DELETE RESTRICT
);

CREATE TABLE alignments (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  concept_id uuid NOT NULL,
  catalog_item_id uuid NOT NULL,
  alignment_type varchar(40) NOT NULL,
  origin varchar(16) NOT NULL DEFAULT 'MANUAL',
  status varchar(16) NOT NULL DEFAULT 'PROPOSED',
  rationale text NOT NULL DEFAULT '',
  created_by uuid NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  decided_by uuid,
  decided_at timestamptz,
  CONSTRAINT uq_alignments_tenant_id UNIQUE (tenant_id, id),
  CONSTRAINT ck_alignments_type CHECK (alignment_type ~ '^[A-Z][A-Z_]{0,39}$'),
  CONSTRAINT ck_alignments_origin CHECK (origin = 'MANUAL'),
  CONSTRAINT ck_alignments_status CHECK (status IN ('PROPOSED', 'APPROVED', 'REJECTED')),
  CONSTRAINT ck_alignments_decision CHECK (
    (status = 'PROPOSED' AND decided_by IS NULL AND decided_at IS NULL)
    OR (status IN ('APPROVED', 'REJECTED') AND decided_by IS NOT NULL AND decided_at IS NOT NULL)),
  CONSTRAINT fk_alignments_concept FOREIGN KEY (tenant_id, concept_id)
    REFERENCES concepts (tenant_id, id) ON DELETE RESTRICT,
  CONSTRAINT fk_alignments_item FOREIGN KEY (tenant_id, catalog_item_id)
    REFERENCES catalog_items (tenant_id, id) ON DELETE RESTRICT,
  CONSTRAINT fk_alignments_created_by FOREIGN KEY (tenant_id, created_by)
    REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT,
  CONSTRAINT fk_alignments_decided_by FOREIGN KEY (tenant_id, decided_by)
    REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT
);

-- Activation: DRAFT to ACTIVE once. Only status and activated_at may change.
CREATE FUNCTION validate_catalog_version_update() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
BEGIN
  IF OLD.status <> 'DRAFT' OR NEW.status <> 'ACTIVE' THEN
    RAISE EXCEPTION 'Only a DRAFT catalogue version can be activated' USING ERRCODE='23514';
  END IF;
  IF (NEW.id, NEW.tenant_id, NEW.catalog_key, NEW.version_label, NEW.created_by, NEW.created_at)
     IS DISTINCT FROM
     (OLD.id, OLD.tenant_id, OLD.catalog_key, OLD.version_label, OLD.created_by, OLD.created_at) THEN
    RAISE EXCEPTION 'Only the status of a catalogue version can change' USING ERRCODE='23514';
  END IF;
  NEW.activated_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER catalog_version_activation BEFORE UPDATE ON catalog_versions
  FOR EACH ROW EXECUTE FUNCTION validate_catalog_version_update();
CREATE TRIGGER immutable_catalog_version_delete BEFORE DELETE ON catalog_versions
  FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();
CREATE TRIGGER immutable_catalog_item BEFORE UPDATE OR DELETE ON catalog_items
  FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();

CREATE FUNCTION validate_alignment_insert() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
BEGIN
  IF NEW.status <> 'PROPOSED' OR NEW.decided_by IS NOT NULL OR NEW.decided_at IS NOT NULL THEN
    RAISE EXCEPTION 'An alignment is always created PROPOSED' USING ERRCODE='23514';
  END IF;
  IF NEW.created_by::text IS DISTINCT FROM NULLIF(current_setting('app.actor_id',true),'') THEN
    RAISE EXCEPTION 'Alignment creator must equal the authenticated transaction actor' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER alignment_insert_checks BEFORE INSERT ON alignments
  FOR EACH ROW EXECUTE FUNCTION validate_alignment_insert();

CREATE FUNCTION validate_alignment_decision() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
BEGIN
  IF NOT pg_has_role(current_user,'spine_human_approver','MEMBER') THEN
    RAISE EXCEPTION 'Only the trusted human approval writer may decide an alignment' USING ERRCODE='42501';
  END IF;
  IF OLD.status <> 'PROPOSED' THEN
    RAISE EXCEPTION 'Only a PROPOSED alignment can be decided' USING ERRCODE='23514';
  END IF;
  IF NEW.status NOT IN ('APPROVED', 'REJECTED') THEN
    RAISE EXCEPTION 'An alignment decision must be APPROVED or REJECTED' USING ERRCODE='23514';
  END IF;
  IF NEW.decided_by::text IS DISTINCT FROM NULLIF(current_setting('app.actor_id',true),'') THEN
    RAISE EXCEPTION 'Decision actor must equal the authenticated transaction actor' USING ERRCODE='23514';
  END IF;
  IF (NEW.id, NEW.tenant_id, NEW.concept_id, NEW.catalog_item_id, NEW.alignment_type, NEW.origin, NEW.rationale, NEW.created_by, NEW.created_at)
     IS DISTINCT FROM
     (OLD.id, OLD.tenant_id, OLD.concept_id, OLD.catalog_item_id, OLD.alignment_type, OLD.origin, OLD.rationale, OLD.created_by, OLD.created_at) THEN
    RAISE EXCEPTION 'Only the decision fields of an alignment can change' USING ERRCODE='23514';
  END IF;
  NEW.decided_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER alignment_decision_checks BEFORE UPDATE ON alignments
  FOR EACH ROW EXECUTE FUNCTION validate_alignment_decision();
CREATE TRIGGER immutable_alignment_delete BEFORE DELETE ON alignments
  FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();

ALTER TABLE catalog_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE catalog_versions FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON catalog_versions FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());
ALTER TABLE catalog_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE catalog_items FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON catalog_items FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());
ALTER TABLE alignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE alignments FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON alignments FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());

GRANT SELECT, INSERT ON catalog_versions TO spine_api;
GRANT UPDATE (status, activated_at) ON catalog_versions TO spine_api;
GRANT SELECT, INSERT ON catalog_items TO spine_api;
GRANT SELECT, INSERT ON alignments TO spine_api;
GRANT SELECT ON catalog_versions, catalog_items TO spine_human_approver;
GRANT SELECT, UPDATE (status, decided_by, decided_at) ON alignments TO spine_human_approver;
GRANT SELECT ON alignments TO spine_human_approver;
