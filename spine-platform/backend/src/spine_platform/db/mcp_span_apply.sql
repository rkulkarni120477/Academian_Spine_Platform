-- Approved span writes (migration 0033): replace_selected_rows and commit_batch (Phase G).
-- The approver role may insert rows only for an approved span proposal, and may update or delete
-- rows only as that proposal names them. The unpack cursor columns move only in the same apply.

GRANT INSERT (id, tenant_id, spine_version_id, row_order, course_id_national, national_cluster,
  national_pathway, course_level, competency_domain, national_skill_statement, target_credential,
  exam_objective_id, workplace_skill_code, required_tool_category, foundation_standard_ref,
  blooms_level, suggested_instr_hours, assessment_method) ON spine_rows TO spine_human_approver;
GRANT SELECT ON tenant_unpack_sessions TO spine_human_approver;
GRANT UPDATE (next_index, open_batch_id, status, content_revision) ON tenant_unpack_sessions
  TO spine_human_approver;

-- Operations whose approval covers row updates (rows), row deletes (row_ids) and row inserts
-- (new_row_ids), with renumbering of the kept rows (kept_row_ids, row_order only).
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
            p.change->>'operation' IN ('update_rows', 'replace_rows', 'commit_batch')
            AND EXISTS (
              SELECT 1 FROM jsonb_array_elements(p.change->'rows') AS r
              WHERE r->>'id' = NEW.id::text
            )
          )
          OR
          (
            -- A delete or span write renumbers the kept rows: only row_order may change on them.
            p.change->>'operation' IN ('delete_subjects', 'replace_rows', 'commit_batch')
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
      AND p.change->>'operation' IN ('delete_subjects', 'replace_rows', 'commit_batch')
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

-- Row inserts: the approver role may insert only the rows a span proposal names as new.
CREATE OR REPLACE FUNCTION guard_mcp_insert() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
DECLARE pid uuid; approved boolean; is_human boolean;
BEGIN
  is_human := pg_has_role(current_user,'spine_human_approver','MEMBER');
  pid := NULLIF(current_setting('app.apply_proposal_id', true), '')::uuid;
  IF pid IS NULL THEN
    IF is_human THEN
      RAISE EXCEPTION 'Approver inserts happen only through an approved proposal' USING ERRCODE='42501';
    END IF;
    RETURN NEW;
  END IF;
  IF NOT is_human THEN
    RAISE EXCEPTION 'Only a human approval may insert rows' USING ERRCODE='42501';
  END IF;
  SELECT EXISTS (
    SELECT 1 FROM action_proposals p
    JOIN action_approvals a ON a.proposal_id = p.id AND a.tenant_id = p.tenant_id
    WHERE p.id = pid AND p.tenant_id = NEW.tenant_id
      AND p.action = 'MCP_WRITE' AND p.resource_type = 'spine_version'
      AND p.resource_id = NEW.spine_version_id::text
      AND p.change->>'operation' IN ('replace_rows', 'commit_batch')
      AND EXISTS (
        SELECT 1 FROM jsonb_array_elements_text(p.change->'new_row_ids') AS r
        WHERE r = NEW.id::text
      )
  ) INTO approved;
  IF NOT approved THEN
    RAISE EXCEPTION 'No human approval covers this row insert' USING ERRCODE='42501';
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS zz_mcp_insert_guard ON spine_rows;
CREATE TRIGGER zz_mcp_insert_guard BEFORE INSERT ON spine_rows
  FOR EACH ROW EXECUTE FUNCTION guard_mcp_insert();
