-- Enrichment apply guard, corrected (migration 0022). Replaces the 0021 function body.
-- Rules:
--   * An ordinary edit that leaves the two reference columns alone is governed by the existing
--     authoring path and passes through unchanged.
--   * A human approver session may not change a reference column outside an approved apply.
--   * During an approved apply (app.apply_proposal_id set) only the two reference columns may
--     change, and only for a row named by an approved UPDATE_ROWS proposal on the same version.
-- Approved and published versions stay immutable through protect_version_content().
CREATE OR REPLACE FUNCTION guard_enrichment_apply() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
DECLARE pid uuid; approved boolean; is_human boolean;
        ref_changed boolean; other_changed boolean;
BEGIN
  is_human := pg_has_role(current_user,'spine_human_approver','MEMBER');
  ref_changed := (NEW.exam_objective_id, NEW.foundation_standard_ref)
                 IS DISTINCT FROM (OLD.exam_objective_id, OLD.foundation_standard_ref);
  other_changed := (to_jsonb(NEW) - 'exam_objective_id' - 'foundation_standard_ref')
                   IS DISTINCT FROM (to_jsonb(OLD) - 'exam_objective_id' - 'foundation_standard_ref');
  pid := NULLIF(current_setting('app.apply_proposal_id', true), '')::uuid;

  IF pid IS NULL THEN
    IF is_human AND ref_changed THEN
      RAISE EXCEPTION 'Reference fields change only through an approved proposal'
        USING ERRCODE='42501';
    END IF;
    RETURN NEW;
  END IF;

  IF NOT is_human THEN
    RAISE EXCEPTION 'Only a human approval may change reference fields' USING ERRCODE='42501';
  END IF;
  IF other_changed THEN
    RAISE EXCEPTION 'Only reference fields may change through an approved proposal'
      USING ERRCODE='23514';
  END IF;
  SELECT EXISTS (
    SELECT 1 FROM action_proposals p
    JOIN action_approvals a ON a.proposal_id = p.id AND a.tenant_id = p.tenant_id
    WHERE p.id = pid AND p.tenant_id = NEW.tenant_id
      AND p.action = 'UPDATE_ROWS' AND p.resource_type = 'spine_version'
      AND p.resource_id = NEW.spine_version_id::text
      AND p.change->>'row_id' = NEW.id::text
  ) INTO approved;
  IF NOT approved THEN
    RAISE EXCEPTION 'No human approval covers this row change' USING ERRCODE='42501';
  END IF;
  RETURN NEW;
END $$;
