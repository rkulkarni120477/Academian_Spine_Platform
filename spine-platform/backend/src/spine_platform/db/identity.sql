-- No new runtime role and no direct privilege on this global identity-only store.
ALTER TABLE public.users ALTER COLUMN cognito_sub TYPE text;
CREATE TABLE public.identity_token_revocations (
    user_id uuid NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
    family_hash varchar(64) NOT NULL CHECK (family_hash ~ '^[0-9a-f]{64}$'),
    revoked_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(user_id,family_hash)
);
REVOKE ALL ON public.identity_token_revocations FROM PUBLIC,
    spine_api,spine_worker,spine_human_approver,spine_reference_importer;

CREATE FUNCTION public.cognito_session_active(p_subject text,p_hash text)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog,public AS $$
    SELECT length(p_subject) BETWEEN 1 AND 256 AND p_hash ~ '^[0-9a-f]{64}$'
      AND EXISTS (
        SELECT 1 FROM public.users u
        JOIN public.tenant_memberships m ON m.user_id=u.id
        JOIN public.tenants t ON t.id=m.tenant_id
        WHERE u.cognito_sub=p_subject AND u.is_active AND m.is_active AND t.is_active
          AND t.id=public.current_tenant_id()
          AND NOT EXISTS (SELECT 1 FROM public.identity_token_revocations r
                          WHERE r.user_id=u.id AND r.family_hash=p_hash)
      )
$$;
CREATE FUNCTION public.revoke_cognito_session(p_subject text,p_hash text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog,public AS $$
DECLARE actor uuid;
BEGIN
    SELECT u.id INTO actor FROM public.users u
      JOIN public.tenant_memberships m ON m.user_id=u.id
      JOIN public.tenants t ON t.id=m.tenant_id
      WHERE u.cognito_sub=p_subject AND u.is_active AND m.is_active AND t.is_active
        AND t.id=public.current_tenant_id()
        AND u.id=nullif(current_setting('app.actor_id',true),'')::uuid;
    IF actor IS NULL OR p_hash IS NULL OR p_hash !~ '^[0-9a-f]{64}$' THEN
        RAISE EXCEPTION 'Authenticated actor context required' USING ERRCODE='42501';
    END IF;
    INSERT INTO public.identity_token_revocations(user_id,family_hash)
    VALUES(actor,p_hash) ON CONFLICT DO NOTHING;
END
$$;
REVOKE ALL ON FUNCTION public.cognito_session_active(text,text),
    public.revoke_cognito_session(text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.cognito_session_active(text,text),
    public.revoke_cognito_session(text,text) TO spine_api;
