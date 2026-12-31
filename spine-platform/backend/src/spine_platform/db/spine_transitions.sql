-- Spine lifecycle transitions (Phase E, state changes). Enforced in the database, not only in code.
--
-- Non-human runtime roles may only move a version to IN_REVIEW (from DRAFT, GENERATED or
-- CHANGES_REQUESTED) or to CHANGES_REQUESTED (from IN_REVIEW). Only the human approver role may
-- approve (IN_REVIEW -> APPROVED) or publish (APPROVED -> PUBLISHED), and may supersede an earlier
-- publication (PUBLISHED -> APPROVED). Nothing else moves a status.

CREATE FUNCTION enforce_version_transition() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
DECLARE human boolean := pg_has_role(current_user,'spine_human_approver','MEMBER');
BEGIN
  IF NEW.status IS NOT DISTINCT FROM OLD.status THEN RETURN NEW; END IF;
  IF human THEN
    IF (OLD.status::text, NEW.status::text) IN (('IN_REVIEW','APPROVED'),('APPROVED','PUBLISHED'),('PUBLISHED','APPROVED')) THEN
      RETURN NEW;
    END IF;
  ELSIF NEW.status::text = 'IN_REVIEW' AND OLD.status::text IN ('DRAFT','GENERATED','CHANGES_REQUESTED') THEN
    RETURN NEW;
  ELSIF NEW.status::text = 'CHANGES_REQUESTED' AND OLD.status::text = 'IN_REVIEW' THEN
    RETURN NEW;
  END IF;
  RAISE EXCEPTION 'Illegal version status transition % -> %', OLD.status, NEW.status USING ERRCODE='23514';
END $$;
CREATE TRIGGER version_transition BEFORE UPDATE OF status ON spine_versions
  FOR EACH ROW EXECUTE FUNCTION enforce_version_transition();

-- protect_version() blocks any change to APPROVED or PUBLISHED versions. The human approver may
-- still change only the lifecycle status and its timestamps in the approve, publish and
-- supersede transitions. Content columns stay frozen (rows are protected separately).
CREATE OR REPLACE FUNCTION protect_version() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
DECLARE lifecycle_only boolean;
BEGIN
  lifecycle_only := TG_OP = 'UPDATE'
    AND pg_has_role(current_user,'spine_human_approver','MEMBER')
    AND (OLD.status::text, NEW.status::text) IN (('APPROVED','PUBLISHED'),('PUBLISHED','APPROVED'))
    AND (to_jsonb(NEW) - ARRAY['status','approved_at','published_at'])
        = (to_jsonb(OLD) - ARRAY['status','approved_at','published_at']);
  IF TG_OP <> 'INSERT' AND OLD.status::text IN ('APPROVED','PUBLISHED') AND NOT lifecycle_only THEN
    RAISE EXCEPTION 'Approved/published version is immutable; create a new version' USING ERRCODE='23514';
  END IF;
  IF TG_OP <> 'DELETE' AND NEW.status::text IN ('APPROVED','PUBLISHED')
    AND NOT pg_has_role(current_user,'spine_human_approver','MEMBER') THEN
    RAISE EXCEPTION 'AI/runtime role cannot approve or publish a version' USING ERRCODE='42501';
  END IF;
  IF TG_OP='DELETE' THEN RETURN OLD; END IF;
  RETURN NEW;
END $$;

-- An assigned SME must be an active SME_REVIEWER member of the same tenant.
CREATE FUNCTION check_sme_assignee() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
BEGIN
  IF NEW.assigned_sme_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM tenant_memberships m
    WHERE m.tenant_id = NEW.tenant_id AND m.user_id = NEW.assigned_sme_id
      AND m.role = 'SME_REVIEWER' AND m.is_active) THEN
    RAISE EXCEPTION 'Assignee must be an active SME reviewer in this tenant' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER sme_assignee BEFORE INSERT OR UPDATE OF assigned_sme_id ON spines
  FOR EACH ROW EXECUTE FUNCTION check_sme_assignee();

-- Column grants for the transition paths. The API role changes assignment and the
-- review-request states; the human approver records publication and the current version.
GRANT UPDATE(status) ON spine_versions TO spine_api;
GRANT UPDATE(assigned_sme_id, status) ON spines TO spine_api;
GRANT UPDATE(current_version_id) ON spines TO spine_human_approver;
GRANT INSERT ON publication_records TO spine_human_approver;
