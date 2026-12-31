-- Operator bootstrap for a NEW authorized database environment, never an app startup task.
-- Group roles have no login/password. Real login roles/Secrets Manager references are provisioned separately.
DO $$
DECLARE role_name text;
BEGIN
  FOREACH role_name IN ARRAY ARRAY['spine_schema_owner','spine_migrator','spine_api','spine_worker','spine_human_approver','spine_reference_importer'] LOOP
    IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=role_name) THEN
      EXECUTE format('CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS',role_name);
    END IF;
    IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname=role_name AND (rolsuper OR rolbypassrls OR rolcreaterole OR rolreplication OR rolcanlogin OR rolcreatedb)) THEN
      RAISE EXCEPTION 'Unsafe pre-existing role attributes; operator review required';
    END IF;
  END LOOP;
END $$;
DO $$
DECLARE role_name text;
BEGIN
  FOREACH role_name IN ARRAY ARRAY['spine_api','spine_worker','spine_human_approver','spine_reference_importer'] LOOP
    IF pg_has_role(role_name,'spine_schema_owner','MEMBER') THEN
      RAISE EXCEPTION 'Runtime/import roles must not inherit schema ownership';
    END IF;
  END LOOP;
  IF pg_has_role('spine_api','spine_human_approver','MEMBER') OR
     pg_has_role('spine_worker','spine_human_approver','MEMBER') THEN
    RAISE EXCEPTION 'API/worker roles must not inherit human approval privileges';
  END IF;
END $$;
GRANT spine_schema_owner TO spine_migrator;
