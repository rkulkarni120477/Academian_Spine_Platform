-- Local tenant directory for the landing page (SPINE_ENV=local only).
-- Returns only slug and name of active tenants. Uses the same owner-only RLS policy as
-- local_login_memberships (0006): the flag app.local_login is set only inside this function.
-- The API role gets EXECUTE on this function and no direct access to tenants.

CREATE OR REPLACE FUNCTION local_tenant_directory()
RETURNS TABLE(slug text, name text)
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
  PERFORM set_config('app.local_login', 'on', true);
  RETURN QUERY
  SELECT t.slug::text, t.name::text
  FROM public.tenants t
  WHERE t.is_active
  ORDER BY t.name, t.slug;
END
$$;

REVOKE ALL ON FUNCTION local_tenant_directory() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION local_tenant_directory() TO spine_api;
