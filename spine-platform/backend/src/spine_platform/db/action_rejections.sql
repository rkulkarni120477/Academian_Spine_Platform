-- Human rejection of an agent proposal (migration 0013). Mirrors action_approvals:
-- human-approver writes only, bound to the authenticated actor, immutable, one per proposal,
-- and refused once the proposal has an approval.
CREATE TABLE action_rejections (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  proposal_id uuid NOT NULL,
  proposal_hash varchar(64) NOT NULL,
  rejected_by uuid NOT NULL,
  reason text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_action_rejections_proposal UNIQUE (tenant_id, proposal_id),
  CONSTRAINT ck_action_rejections_reason CHECK (char_length(reason) BETWEEN 1 AND 1000),
  FOREIGN KEY (tenant_id, proposal_id, proposal_hash)
    REFERENCES action_proposals (tenant_id, id, proposal_hash) ON DELETE RESTRICT,
  FOREIGN KEY (tenant_id, rejected_by) REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT
);

CREATE FUNCTION validate_human_rejection() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
BEGIN
  IF NOT pg_has_role(current_user,'spine_human_approver','MEMBER') THEN
    RAISE EXCEPTION 'Only the trusted human approval writer may record a rejection' USING ERRCODE='42501';
  END IF;
  IF NEW.rejected_by::text IS DISTINCT FROM NULLIF(current_setting('app.actor_id',true),'') THEN
    RAISE EXCEPTION 'Rejection actor must equal the authenticated transaction actor' USING ERRCODE='23514';
  END IF;
  IF EXISTS(SELECT 1 FROM action_approvals a WHERE a.tenant_id=NEW.tenant_id AND a.proposal_id=NEW.proposal_id) THEN
    RAISE EXCEPTION 'A proposal with an approval cannot be rejected' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER human_action_rejection BEFORE INSERT ON action_rejections
  FOR EACH ROW EXECUTE FUNCTION validate_human_rejection();
CREATE TRIGGER immutable_action_rejection BEFORE UPDATE OR DELETE ON action_rejections
  FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();

ALTER TABLE action_rejections ENABLE ROW LEVEL SECURITY;
ALTER TABLE action_rejections FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON action_rejections FOR ALL TO PUBLIC
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());
GRANT SELECT ON action_rejections TO spine_api;
GRANT INSERT, SELECT ON action_rejections TO spine_human_approver;
