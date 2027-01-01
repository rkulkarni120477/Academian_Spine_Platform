-- Approved MCP row writes (migration 0028).
-- The approver role may write the 14 national fields and the version revision, and only inside an
-- approved MCP_WRITE apply for rows the approval names. Ordinary human-role changes are refused.
GRANT UPDATE (national_cluster, national_pathway, course_id_national, course_level,
  competency_domain, national_skill_statement, target_credential, exam_objective_id,
  workplace_skill_code, required_tool_category, foundation_standard_ref, blooms_level,
  suggested_instr_hours, assessment_method) ON spine_rows TO spine_human_approver;
GRANT UPDATE (content_revision) ON spine_versions TO spine_human_approver;

-- Replaces the guard from migration 0022. The enrichment rules are unchanged for enrichment
-- proposals. An MCP_WRITE approval covers any national field, for the rows it lists.
CREATE OR REPLACE FUNCTION guard_enrichment_apply() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
DECLARE pid uuid; approved boolean; is_human boolean; pact text;
        ref_changed boolean; other_changed boolean;
BEGIN
  is_human := pg_has_role(current_user,'spine_human_approver','MEMBER');
  ref_changed := (NEW.exam_objective_id, NEW.foundation_standard_ref)
                 IS DISTINCT FROM (OLD.exam_objective_id, OLD.foundation_standard_ref);
  other_changed := (to_jsonb(NEW) - 'exam_objective_id' - 'foundation_standard_ref')
                   IS DISTINCT FROM (to_jsonb(OLD) - 'exam_objective_id' - 'foundation_standard_ref');
  pid := NULLIF(current_setting('app.apply_proposal_id', true), '')::uuid;

  IF pid IS NULL THEN
    IF is_human AND (ref_changed OR other_changed) THEN
      RAISE EXCEPTION 'Approver changes to spine rows happen only through an approved proposal'
        USING ERRCODE='42501';
    END IF;
    RETURN NEW;
  END IF;

  IF NOT is_human THEN
    RAISE EXCEPTION 'Only a human approval may change reference fields' USING ERRCODE='42501';
  END IF;

  SELECT p.action INTO pact FROM action_proposals p WHERE p.id = pid AND p.tenant_id = NEW.tenant_id;

  IF pact = 'MCP_WRITE' THEN
    SELECT EXISTS (
      SELECT 1 FROM action_proposals p
      JOIN action_approvals a ON a.proposal_id = p.id AND a.tenant_id = p.tenant_id
      WHERE p.id = pid AND p.tenant_id = NEW.tenant_id
        AND p.action = 'MCP_WRITE' AND p.resource_type = 'spine_version'
        AND p.resource_id = NEW.spine_version_id::text
        AND EXISTS (
          SELECT 1 FROM jsonb_array_elements(p.change->'rows') AS r
          WHERE r->>'id' = NEW.id::text
        )
    ) INTO approved;
    IF NOT approved THEN
      RAISE EXCEPTION 'No human approval covers this row change' USING ERRCODE='42501';
    END IF;
    RETURN NEW;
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
