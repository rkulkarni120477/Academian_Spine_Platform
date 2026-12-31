-- Approved enrichment apply (migration 0021). Only a human approver session may write the two
-- reference fields, and only for a row named by an approved UPDATE_ROWS proposal on the same
-- version. Approved and published versions stay immutable through protect_version_content().
CREATE FUNCTION guard_enrichment_apply() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
DECLARE pid uuid; approved boolean;
BEGIN
  IF NOT pg_has_role(current_user,'spine_human_approver','MEMBER') THEN
    RAISE EXCEPTION 'Only a human approval may change reference fields' USING ERRCODE='42501';
  END IF;
  pid := NULLIF(current_setting('app.apply_proposal_id', true), '')::uuid;
  IF pid IS NULL THEN
    RAISE EXCEPTION 'No approved proposal is being applied' USING ERRCODE='42501';
  END IF;
  IF (to_jsonb(NEW) - 'exam_objective_id' - 'foundation_standard_ref')
     IS DISTINCT FROM (to_jsonb(OLD) - 'exam_objective_id' - 'foundation_standard_ref') THEN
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
-- Named to fire after immutable_rows (Postgres runs BEFORE triggers in name order).
CREATE TRIGGER zz_enrichment_apply_guard BEFORE UPDATE ON spine_rows
  FOR EACH ROW EXECUTE FUNCTION guard_enrichment_apply();

GRANT SELECT ON spine_rows TO spine_human_approver;
GRANT UPDATE (exam_objective_id, foundation_standard_ref) ON spine_rows TO spine_human_approver;
GRANT SELECT ON spine_versions TO spine_human_approver;
GRANT SELECT ON action_proposals, action_approvals TO spine_human_approver;
GRANT INSERT ON audit_events TO spine_human_approver;
