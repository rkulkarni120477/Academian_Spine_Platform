-- Unpack cursor guard (migration 0034). The approver role may change a session's cursor columns
-- only inside an approved commit_batch apply for that same session. The API role is not limited.

CREATE OR REPLACE FUNCTION guard_mcp_cursor() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
DECLARE pid uuid; approved boolean; is_human boolean;
BEGIN
  is_human := pg_has_role(current_user,'spine_human_approver','MEMBER');
  IF NOT is_human THEN
    RETURN NEW;
  END IF;
  pid := NULLIF(current_setting('app.apply_proposal_id', true), '')::uuid;
  IF pid IS NULL THEN
    RAISE EXCEPTION 'Approver changes to unpack sessions happen only through an approved proposal'
      USING ERRCODE='42501';
  END IF;
  SELECT EXISTS (
    SELECT 1 FROM action_proposals p
    JOIN action_approvals a ON a.proposal_id = p.id AND a.tenant_id = p.tenant_id
    WHERE p.id = pid AND p.tenant_id = OLD.tenant_id
      AND p.action = 'MCP_WRITE' AND p.resource_type = 'spine_version'
      AND p.change->>'operation' = 'commit_batch'
      AND p.change->>'session_id' = OLD.id::text
  ) INTO approved;
  IF NOT approved THEN
    RAISE EXCEPTION 'No human approval covers this cursor change' USING ERRCODE='42501';
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS zz_mcp_cursor_guard ON tenant_unpack_sessions;
CREATE TRIGGER zz_mcp_cursor_guard BEFORE UPDATE ON tenant_unpack_sessions
  FOR EACH ROW EXECUTE FUNCTION guard_mcp_cursor();
