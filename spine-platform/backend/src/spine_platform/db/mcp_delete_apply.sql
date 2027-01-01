-- Approved MCP subject deletes (migration 0031). Deleting rows needs an approved delete_subjects
-- proposal, and kept rows may only be renumbered (row_order). The update rule from 0030 is kept.
GRANT DELETE ON spine_rows TO spine_human_approver;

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
    IF is_human AND ref_changed THEN
      RAISE EXCEPTION 'Reference fields change only through an approved proposal'
        USING ERRCODE='42501';
    END IF;
    IF is_human AND other_changed THEN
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
        AND (
          (
            p.change->>'operation' = 'update_rows'
            AND EXISTS (
              SELECT 1 FROM jsonb_array_elements(p.change->'rows') AS r
              WHERE r->>'id' = NEW.id::text
            )
          )
          OR
          (
            -- A delete renumbers the kept rows: only row_order may change on them.
            p.change->>'operation' = 'delete_subjects'
            AND EXISTS (
              SELECT 1 FROM jsonb_array_elements_text(p.change->'kept_row_ids') AS k
              WHERE k = NEW.id::text
            )
            AND (to_jsonb(NEW) - 'row_order') = (to_jsonb(OLD) - 'row_order')
          )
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

-- Row deletes: the approver role may delete only rows an approved delete_subjects proposal names,
-- inside its apply. Other roles are refused by their grants or by this trigger.
CREATE OR REPLACE FUNCTION guard_mcp_delete() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
DECLARE pid uuid; approved boolean; is_human boolean;
BEGIN
  is_human := pg_has_role(current_user,'spine_human_approver','MEMBER');
  pid := NULLIF(current_setting('app.apply_proposal_id', true), '')::uuid;
  IF pid IS NULL THEN
    IF is_human THEN
      RAISE EXCEPTION 'Approver deletes happen only through an approved proposal' USING ERRCODE='42501';
    END IF;
    RETURN OLD;
  END IF;
  IF NOT is_human THEN
    RAISE EXCEPTION 'Only a human approval may delete rows' USING ERRCODE='42501';
  END IF;
  SELECT EXISTS (
    SELECT 1 FROM action_proposals p
    JOIN action_approvals a ON a.proposal_id = p.id AND a.tenant_id = p.tenant_id
    WHERE p.id = pid AND p.tenant_id = OLD.tenant_id
      AND p.action = 'MCP_WRITE' AND p.resource_type = 'spine_version'
      AND p.resource_id = OLD.spine_version_id::text
      AND p.change->>'operation' = 'delete_subjects'
      AND EXISTS (
        SELECT 1 FROM jsonb_array_elements_text(p.change->'row_ids') AS r
        WHERE r = OLD.id::text
      )
  ) INTO approved;
  IF NOT approved THEN
    RAISE EXCEPTION 'No human approval covers this row delete' USING ERRCODE='42501';
  END IF;
  RETURN OLD;
END $$;
CREATE TRIGGER zz_mcp_delete_guard BEFORE DELETE ON spine_rows
  FOR EACH ROW EXECUTE FUNCTION guard_mcp_delete();
