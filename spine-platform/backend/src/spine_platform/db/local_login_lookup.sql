-- Local login lookup (SPINE_ENV=local only). Replaces the function from 0005.
-- tenants and tenant_memberships have tenant-scoped RLS, and the login lookup runs before
-- any tenant is known. The owner gets read access to those two tables only while the
-- transaction-local flag app.local_login is 'on', which only this function sets. The API
-- role is not the owner and cannot see or use the flag.

DROP POLICY IF EXISTS local_login_lookup_tenants ON tenants;
CREATE POLICY local_login_lookup_tenants ON tenants FOR SELECT TO spine_schema_owner
  USING (current_setting('app.local_login', true) = 'on');
DROP POLICY IF EXISTS local_login_lookup_memberships ON tenant_memberships;
CREATE POLICY local_login_lookup_memberships ON tenant_memberships FOR SELECT TO spine_schema_owner
  USING (current_setting('app.local_login', true) = 'on');

CREATE OR REPLACE FUNCTION local_login_memberships(p_email text)
RETURNS TABLE(
  user_id uuid,
  cognito_sub text,
  password_hash text,
  tenant_id uuid,
  tenant_slug text,
  tenant_name text,
  role text
)
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
  PERFORM set_config('app.local_login', 'on', true);
  RETURN QUERY
  SELECT u.id, u.cognito_sub::text, c.password_hash::text, t.id, t.slug::text, t.name::text, m.role::text
  FROM public.users u
  JOIN public.local_credentials c ON c.user_id = u.id
  JOIN public.tenant_memberships m ON m.user_id = u.id AND m.is_active
  JOIN public.tenants t ON t.id = m.tenant_id AND t.is_active
  WHERE u.is_active
    AND length(p_email) BETWEEN 3 AND 254
    AND lower(u.email) = lower(p_email)
  ORDER BY t.slug;
END
$$;
