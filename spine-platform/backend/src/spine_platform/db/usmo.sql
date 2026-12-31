-- USMO registry entries and concept proposals (Phase E, reference model).
-- usmo_entries: tenant-shared registry imported by an ADMIN. The API role inserts; rows are
-- immutable (a re-import of a usmo_id is refused, never overwritten).
-- concepts: a PROPOSED tie between one spine row and one registry entry, created by the API.
-- Only the human approver can move a concept from PROPOSED to APPROVED or REJECTED, and only
-- as the authenticated actor. Other columns never change after insert.

CREATE TABLE usmo_entries (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  usmo_id varchar(64) NOT NULL,
  title varchar(500) NOT NULL,
  description text NOT NULL DEFAULT '',
  k12_subject_code varchar(64),
  created_by uuid NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_usmo_entries_tenant_id UNIQUE (tenant_id, id),
  CONSTRAINT uq_usmo_entries_usmo_id UNIQUE (tenant_id, usmo_id),
  CONSTRAINT ck_usmo_entries_usmo_id CHECK (char_length(btrim(usmo_id)) BETWEEN 1 AND 64),
  CONSTRAINT ck_usmo_entries_title CHECK (char_length(btrim(title)) BETWEEN 1 AND 500),
  CONSTRAINT fk_usmo_entries_created_by FOREIGN KEY (tenant_id, created_by)
    REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT
);

CREATE TABLE concepts (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  spine_row_id uuid NOT NULL,
  usmo_entry_id uuid NOT NULL,
  label varchar(500) NOT NULL,
  origin varchar(16) NOT NULL DEFAULT 'MANUAL',
  status varchar(16) NOT NULL DEFAULT 'PROPOSED',
  created_by uuid NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  decided_by uuid,
  decided_at timestamptz,
  CONSTRAINT uq_concepts_tenant_id UNIQUE (tenant_id, id),
  CONSTRAINT ck_concepts_label CHECK (char_length(btrim(label)) BETWEEN 1 AND 500),
  CONSTRAINT ck_concepts_origin CHECK (origin = 'MANUAL'),
  CONSTRAINT ck_concepts_status CHECK (status IN ('PROPOSED', 'APPROVED', 'REJECTED')),
  CONSTRAINT ck_concepts_decision CHECK (
    (status = 'PROPOSED' AND decided_by IS NULL AND decided_at IS NULL)
    OR (status IN ('APPROVED', 'REJECTED') AND decided_by IS NOT NULL AND decided_at IS NOT NULL)),
  CONSTRAINT fk_concepts_row FOREIGN KEY (tenant_id, spine_row_id)
    REFERENCES spine_rows (tenant_id, id) ON DELETE RESTRICT,
  CONSTRAINT fk_concepts_usmo FOREIGN KEY (tenant_id, usmo_entry_id)
    REFERENCES usmo_entries (tenant_id, id) ON DELETE RESTRICT,
  CONSTRAINT fk_concepts_created_by FOREIGN KEY (tenant_id, created_by)
    REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT,
  CONSTRAINT fk_concepts_decided_by FOREIGN KEY (tenant_id, decided_by)
    REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT
);

CREATE FUNCTION validate_concept_insert() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
BEGIN
  IF NEW.status <> 'PROPOSED' OR NEW.decided_by IS NOT NULL OR NEW.decided_at IS NOT NULL THEN
    RAISE EXCEPTION 'A concept is always created PROPOSED' USING ERRCODE='23514';
  END IF;
  IF NEW.created_by::text IS DISTINCT FROM NULLIF(current_setting('app.actor_id',true),'') THEN
    RAISE EXCEPTION 'Concept creator must equal the authenticated transaction actor' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER concept_insert_checks BEFORE INSERT ON concepts
  FOR EACH ROW EXECUTE FUNCTION validate_concept_insert();

CREATE FUNCTION validate_concept_decision() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
BEGIN
  IF NOT pg_has_role(current_user,'spine_human_approver','MEMBER') THEN
    RAISE EXCEPTION 'Only the trusted human approval writer may decide a concept' USING ERRCODE='42501';
  END IF;
  IF OLD.status <> 'PROPOSED' THEN
    RAISE EXCEPTION 'Only a PROPOSED concept can be decided' USING ERRCODE='23514';
  END IF;
  IF NEW.status NOT IN ('APPROVED', 'REJECTED') THEN
    RAISE EXCEPTION 'A concept decision must be APPROVED or REJECTED' USING ERRCODE='23514';
  END IF;
  IF NEW.decided_by::text IS DISTINCT FROM NULLIF(current_setting('app.actor_id',true),'') THEN
    RAISE EXCEPTION 'Decision actor must equal the authenticated transaction actor' USING ERRCODE='23514';
  END IF;
  IF (NEW.id, NEW.tenant_id, NEW.spine_row_id, NEW.usmo_entry_id, NEW.label, NEW.origin, NEW.created_by, NEW.created_at)
     IS DISTINCT FROM
     (OLD.id, OLD.tenant_id, OLD.spine_row_id, OLD.usmo_entry_id, OLD.label, OLD.origin, OLD.created_by, OLD.created_at) THEN
    RAISE EXCEPTION 'Only the decision fields of a concept can change' USING ERRCODE='23514';
  END IF;
  NEW.decided_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER concept_decision_checks BEFORE UPDATE ON concepts
  FOR EACH ROW EXECUTE FUNCTION validate_concept_decision();
CREATE TRIGGER immutable_concept_delete BEFORE DELETE ON concepts
  FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();
CREATE TRIGGER immutable_usmo_entry BEFORE UPDATE OR DELETE ON usmo_entries
  FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();

ALTER TABLE usmo_entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE usmo_entries FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON usmo_entries FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());
ALTER TABLE concepts ENABLE ROW LEVEL SECURITY;
ALTER TABLE concepts FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON concepts FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());

GRANT SELECT, INSERT ON usmo_entries TO spine_api;
GRANT SELECT, INSERT ON concepts TO spine_api;
GRANT SELECT ON usmo_entries TO spine_human_approver;
GRANT SELECT, UPDATE (status, decided_by, decided_at) ON concepts TO spine_human_approver;
GRANT SELECT ON concepts TO spine_human_approver;
