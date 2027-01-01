-- Approved ALIGN_CATALOGUE apply (migration 0025). An alignment is normally created PROPOSED by
-- the API and decided by a human. The one exception: a human approver session, inside an apply
-- for an approved ALIGN_CATALOGUE proposal, may create the alignment directly as APPROVED. The
-- insert must match that proposal exactly, on an approved concept of the same version.
CREATE OR REPLACE FUNCTION validate_alignment_insert() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
DECLARE pid uuid; covered boolean; duplicate boolean;
BEGIN
  IF pg_has_role(current_user,'spine_human_approver','MEMBER')
     AND NULLIF(current_setting('app.apply_proposal_id', true), '') IS NOT NULL THEN
    pid := current_setting('app.apply_proposal_id', true)::uuid;
    IF NEW.status <> 'APPROVED' OR NEW.origin <> 'MANUAL'
       OR NEW.decided_by IS NULL OR NEW.decided_at IS NULL THEN
      RAISE EXCEPTION 'An applied alignment is created APPROVED by a human' USING ERRCODE='23514';
    END IF;
    IF NEW.created_by::text IS DISTINCT FROM NULLIF(current_setting('app.actor_id',true),'')
       OR NEW.decided_by IS DISTINCT FROM NEW.created_by THEN
      RAISE EXCEPTION 'Applied alignment actor must be the authenticated human' USING ERRCODE='23514';
    END IF;
    SELECT EXISTS (
      SELECT 1 FROM action_proposals p
      JOIN action_approvals a ON a.proposal_id = p.id AND a.tenant_id = p.tenant_id
      JOIN concepts c ON c.id = NEW.concept_id AND c.tenant_id = NEW.tenant_id
      JOIN spine_rows r ON r.id = c.spine_row_id AND r.tenant_id = c.tenant_id
      WHERE p.id = pid AND p.tenant_id = NEW.tenant_id
        AND p.action = 'ALIGN_CATALOGUE' AND p.agent_name = 'alignment'
        AND p.resource_type = 'spine_version' AND p.resource_id = r.spine_version_id::text
        AND p.change->>'concept_id' = NEW.concept_id::text
        AND p.change->>'catalog_item_id' = NEW.catalog_item_id::text
        AND p.change->>'alignment_type' = NEW.alignment_type
        AND c.status = 'APPROVED'
    ) INTO covered;
    IF NOT covered THEN
      RAISE EXCEPTION 'No human approval covers this alignment' USING ERRCODE='42501';
    END IF;
    SELECT EXISTS (
      SELECT 1 FROM alignments a
      WHERE a.tenant_id = NEW.tenant_id AND a.concept_id = NEW.concept_id
        AND a.catalog_item_id = NEW.catalog_item_id AND a.status = 'APPROVED'
    ) INTO duplicate;
    IF duplicate THEN
      RAISE EXCEPTION 'This concept is already aligned to that item' USING ERRCODE='23505';
    END IF;
    RETURN NEW;
  END IF;

  IF NEW.status <> 'PROPOSED' OR NEW.decided_by IS NOT NULL OR NEW.decided_at IS NOT NULL THEN
    RAISE EXCEPTION 'An alignment is always created PROPOSED' USING ERRCODE='23514';
  END IF;
  IF NEW.created_by::text IS DISTINCT FROM NULLIF(current_setting('app.actor_id',true),'') THEN
    RAISE EXCEPTION 'Alignment creator must equal the authenticated transaction actor' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$;
GRANT INSERT ON alignments TO spine_human_approver;
GRANT SELECT ON concepts TO spine_human_approver;
