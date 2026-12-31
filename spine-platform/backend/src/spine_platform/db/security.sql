-- These functions are SECURITY INVOKER. None bypass RLS or change database roles.
CREATE FUNCTION current_tenant_id() RETURNS uuid LANGUAGE sql STABLE
SET search_path = pg_catalog,public AS $$
  SELECT NULLIF(current_setting('app.tenant_id',true),'')::uuid
$$;

CREATE FUNCTION reject_historical_mutation() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
BEGIN
  RAISE EXCEPTION 'Historical governance/audit records are append-only' USING ERRCODE='23514';
END $$;

CREATE FUNCTION hash_proposal() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
DECLARE exact_change jsonb;
BEGIN
  exact_change := jsonb_build_object('action',NEW.action,'resource_type',NEW.resource_type,
    'resource_id',NEW.resource_id,'expected_revision',NEW.expected_revision,'change',NEW.change);
  NEW.proposal_hash := encode(sha256(convert_to(exact_change::text,'UTF8')),'hex');
  RETURN NEW;
END $$;
CREATE TRIGGER proposal_hash BEFORE INSERT ON action_proposals FOR EACH ROW EXECUTE FUNCTION hash_proposal();
CREATE TRIGGER immutable_proposal BEFORE UPDATE OR DELETE ON action_proposals FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();
CREATE TRIGGER immutable_action_approval BEFORE UPDATE OR DELETE ON action_approvals FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();
CREATE TRIGGER immutable_audit BEFORE UPDATE OR DELETE ON audit_events FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();
CREATE TRIGGER immutable_review_approval BEFORE UPDATE OR DELETE ON approvals FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();
CREATE TRIGGER immutable_publication BEFORE UPDATE OR DELETE ON publication_records FOR EACH ROW EXECUTE FUNCTION reject_historical_mutation();

CREATE FUNCTION validate_human_approval() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
DECLARE proposal action_proposals%ROWTYPE;
BEGIN
  IF NOT pg_has_role(current_user,'spine_human_approver','MEMBER') THEN
    RAISE EXCEPTION 'Only the trusted human approval writer may record approval' USING ERRCODE='42501';
  END IF;
  IF NEW.approved_by::text IS DISTINCT FROM NULLIF(current_setting('app.actor_id',true),'') THEN
    RAISE EXCEPTION 'Approval actor must equal the authenticated transaction actor' USING ERRCODE='23514';
  END IF;
  IF NOT EXISTS(SELECT 1 FROM tenant_memberships m JOIN users u ON u.id=m.user_id
    WHERE m.tenant_id=NEW.tenant_id AND m.user_id=NEW.approved_by AND m.is_active AND u.is_active) THEN
    RAISE EXCEPTION 'Approver requires active tenant membership' USING ERRCODE='23514';
  END IF;
  SELECT * INTO proposal FROM action_proposals WHERE tenant_id=NEW.tenant_id AND id=NEW.proposal_id;
  IF NOT FOUND OR proposal.proposal_hash IS DISTINCT FROM NEW.proposal_hash
     OR proposal.change IS DISTINCT FROM NEW.approved_change THEN
    RAISE EXCEPTION 'Approval must bind the exact immutable proposal' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER human_action_approval BEFORE INSERT ON action_approvals FOR EACH ROW EXECUTE FUNCTION validate_human_approval();

CREATE FUNCTION protect_version() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
BEGIN
  IF TG_OP <> 'INSERT' AND OLD.status::text IN ('APPROVED','PUBLISHED') THEN
    RAISE EXCEPTION 'Approved/published version is immutable; create a new version' USING ERRCODE='23514';
  END IF;
  IF TG_OP <> 'DELETE' AND NEW.status::text IN ('APPROVED','PUBLISHED')
    AND NOT pg_has_role(current_user,'spine_human_approver','MEMBER') THEN
    RAISE EXCEPTION 'AI/runtime role cannot approve or publish a version' USING ERRCODE='42501';
  END IF;
  IF TG_OP='DELETE' THEN RETURN OLD; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER immutable_version BEFORE INSERT OR UPDATE OR DELETE ON spine_versions FOR EACH ROW EXECUTE FUNCTION protect_version();

CREATE FUNCTION protect_spine_status() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
BEGIN
  IF NEW.status::text IN ('APPROVED','PUBLISHED') AND
     (TG_OP='INSERT' OR NEW.status IS DISTINCT FROM OLD.status) AND
     NOT pg_has_role(current_user,'spine_human_approver','MEMBER') THEN
    RAISE EXCEPTION 'Only an authorized human can approve or publish' USING ERRCODE='42501';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER human_spine_status BEFORE INSERT OR UPDATE ON spines FOR EACH ROW EXECUTE FUNCTION protect_spine_status();

CREATE FUNCTION protect_version_content() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,public AS $$
DECLARE candidate jsonb; records jsonb[]; version_key uuid; scope_id uuid; frozen boolean;
BEGIN
  IF TG_OP='INSERT' THEN records:=ARRAY[to_jsonb(NEW)];
  ELSIF TG_OP='DELETE' THEN records:=ARRAY[to_jsonb(OLD)];
  ELSE records:=ARRAY[to_jsonb(OLD),to_jsonb(NEW)]; END IF;
  FOREACH candidate IN ARRAY records LOOP
    scope_id := (candidate->>'tenant_id')::uuid;
    version_key := (candidate->>TG_ARGV[0])::uuid;
    IF TG_ARGV[1]='concept' THEN
      SELECT v.status::text IN ('APPROVED','PUBLISHED') INTO frozen FROM version_concepts c
        JOIN spine_versions v ON v.id=c.spine_version_id AND v.tenant_id=c.tenant_id
        WHERE c.id=version_key AND c.tenant_id=scope_id FOR SHARE OF v;
    ELSE
      SELECT status::text IN ('APPROVED','PUBLISHED') INTO frozen FROM spine_versions
        WHERE id=version_key AND tenant_id=scope_id FOR SHARE;
    END IF;
    IF frozen THEN RAISE EXCEPTION 'Approved version content is immutable' USING ERRCODE='23514'; END IF;
  END LOOP;
  IF TG_OP='DELETE' THEN RETURN OLD; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER immutable_rows BEFORE INSERT OR UPDATE OR DELETE ON spine_rows FOR EACH ROW EXECUTE FUNCTION protect_version_content('spine_version_id','version');
CREATE TRIGGER immutable_concepts BEFORE INSERT OR UPDATE OR DELETE ON version_concepts FOR EACH ROW EXECUTE FUNCTION protect_version_content('spine_version_id','version');
CREATE TRIGGER immutable_alignments BEFORE INSERT OR UPDATE OR DELETE ON concept_alignments FOR EACH ROW EXECUTE FUNCTION protect_version_content('version_concept_id','concept');
CREATE TRIGGER immutable_members BEFORE INSERT OR UPDATE OR DELETE ON concept_members FOR EACH ROW EXECUTE FUNCTION protect_version_content('version_concept_id','concept');
CREATE TRIGGER immutable_evidence_links BEFORE INSERT OR UPDATE OR DELETE ON spine_version_evidence FOR EACH ROW EXECUTE FUNCTION protect_version_content('spine_version_id','version');
CREATE TRIGGER immutable_library_bindings BEFORE INSERT OR UPDATE OR DELETE ON spine_library_bindings FOR EACH ROW EXECUTE FUNCTION protect_version_content('spine_version_id','version');

-- Global user identities are only visible through membership of the selected
-- tenant. Login/provisioning gets a separate, reviewed interface in Phase D.
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE users FORCE ROW LEVEL SECURITY;
CREATE POLICY identity_owner ON users TO spine_schema_owner USING (true) WITH CHECK (true);
CREATE POLICY tenant_directory ON users FOR SELECT TO spine_api,spine_worker,spine_human_approver
USING (EXISTS(SELECT 1 FROM tenant_memberships m WHERE m.user_id=users.id AND m.tenant_id=current_tenant_id()));
