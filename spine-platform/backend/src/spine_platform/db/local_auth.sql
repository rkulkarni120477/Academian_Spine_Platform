-- Local development password login (SPINE_ENV=local only). Replaced by Cognito for deployed use.
-- Passwords are stored as scrypt hashes. The runtime API role can read them only through the
-- narrow lookup function below; it cannot read or write the credentials table directly.

CREATE TABLE local_credentials (
  -- No foreign key: users has forced RLS, which makes the FK check fail for the owner role.
  -- The seed script and the login function join against users; orphans are never matched.
  user_id uuid PRIMARY KEY,
  password_hash text NOT NULL CHECK (length(password_hash) BETWEEN 40 AND 512),
  updated_at timestamptz NOT NULL DEFAULT now()
);

REVOKE ALL ON local_credentials FROM PUBLIC;
ALTER TABLE local_credentials ENABLE ROW LEVEL SECURITY;
ALTER TABLE local_credentials FORCE ROW LEVEL SECURITY;
CREATE POLICY local_credentials_owner ON local_credentials TO spine_schema_owner
  USING (true) WITH CHECK (true);

CREATE FUNCTION local_login_memberships(p_email text)
RETURNS TABLE(
  user_id uuid,
  cognito_sub text,
  password_hash text,
  tenant_id uuid,
  tenant_slug text,
  tenant_name text,
  role text
)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
  SELECT u.id, u.cognito_sub, c.password_hash, t.id, t.slug, t.name, m.role::text
  FROM public.users u
  JOIN public.local_credentials c ON c.user_id = u.id
  JOIN public.tenant_memberships m ON m.user_id = u.id AND m.is_active
  JOIN public.tenants t ON t.id = m.tenant_id AND t.is_active
  WHERE u.is_active
    AND length(p_email) BETWEEN 3 AND 254
    AND lower(u.email) = lower(p_email)
  ORDER BY t.slug
$$;

REVOKE ALL ON FUNCTION local_login_memberships(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION local_login_memberships(text) TO spine_api;
