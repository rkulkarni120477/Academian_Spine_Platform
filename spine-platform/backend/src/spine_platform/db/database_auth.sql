-- Database identity for token authentication (replaces Cognito at runtime until Cognito is
-- enabled for production; see docs/DECISIONS-LOG.md).
--
-- identity_sessions: one row per issued bearer token. Only the SHA-256 of the token is stored.
-- platform_roles: global SUPER_ADMIN grants. Not tenant-scoped.
-- tenant_user_roles: many roles per member of a tenant (tenant-scoped RLS, composite FK).
--
-- The API role reaches identity_sessions and platform_roles only through SECURITY DEFINER functions.
-- Those functions set the transaction flag app.identity_function, which the owner-only policies
-- below check, so the owner can read and write tenant_user_roles and tenant_memberships for
-- identity work without the API role having that access.

CREATE TABLE IF NOT EXISTS identity_sessions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  -- No foreign key: users has forced RLS, which makes FK checks fail for the owner role.
  user_id uuid NOT NULL,
  token_hash varchar(64) NOT NULL UNIQUE CHECK (token_hash ~ '^[0-9a-f]{64}$'),
  -- NULL: any active membership. Set: the session is limited to that tenant (tenant-scoped login).
  tenant_scope uuid NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  last_seen_at timestamptz NOT NULL DEFAULT now(),
  revoked_at timestamptz NULL
);

CREATE TABLE IF NOT EXISTS platform_roles (
  user_id uuid PRIMARY KEY,
  role varchar(32) NOT NULL CONSTRAINT ck_platform_role CHECK (role = 'SUPER_ADMIN'),
  granted_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tenant_user_roles (
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
  user_id uuid NOT NULL,
  role varchar(32) NOT NULL CONSTRAINT ck_tenant_user_role
    CHECK (role IN ('CREATOR','SME_REVIEWER','VIEWER','ADMIN')),
  granted_by uuid NULL,
  granted_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, user_id, role),
  FOREIGN KEY (tenant_id, user_id) REFERENCES tenant_memberships (tenant_id, user_id)
    ON DELETE CASCADE
);

REVOKE ALL ON identity_sessions, platform_roles FROM PUBLIC;
REVOKE ALL ON tenant_user_roles FROM PUBLIC;

ALTER TABLE tenant_user_roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_user_roles FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON tenant_user_roles;
CREATE POLICY tenant_isolation ON tenant_user_roles
  USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id());
DROP POLICY IF EXISTS identity_function_roles ON tenant_user_roles;
CREATE POLICY identity_function_roles ON tenant_user_roles TO spine_schema_owner
  USING (current_setting('app.identity_function', true) = 'on')
  WITH CHECK (current_setting('app.identity_function', true) = 'on');

DROP POLICY IF EXISTS identity_function_memberships ON tenant_memberships;
CREATE POLICY identity_function_memberships ON tenant_memberships TO spine_schema_owner
  USING (current_setting('app.identity_function', true) = 'on')
  WITH CHECK (current_setting('app.identity_function', true) = 'on');

-- Login, session resolve and administration read tenants (owner only, under the same flag).
DROP POLICY IF EXISTS identity_function_tenants ON tenants;
CREATE POLICY identity_function_tenants ON tenants TO spine_schema_owner
  USING (current_setting('app.identity_function', true) = 'on');

GRANT SELECT, INSERT, UPDATE, DELETE ON tenant_user_roles TO spine_api;

-- Login: one row per active tenant the user may enter (or one row with NULL tenant columns).
-- A platform super administrator may enter every active tenant, and holds the SUPER_ADMIN role in each.
CREATE OR REPLACE FUNCTION identity_login_lookup(p_email text)
RETURNS TABLE(
  user_id uuid, email text, name text, cognito_sub text, password_hash text,
  is_platform_admin boolean, tenant_id uuid, tenant_slug text, tenant_name text, roles text[]
)
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
  PERFORM set_config('app.identity_function', 'on', true);
  RETURN QUERY
  SELECT u.id, u.email::text, u.name::text, u.cognito_sub::text, c.password_hash::text,
         (p.user_id IS NOT NULL), t.id, t.slug::text, t.name::text,
         CASE WHEN t.id IS NULL THEN NULL ELSE COALESCE(
           (SELECT array_agg(r.role::text ORDER BY r.role)
              FROM public.tenant_user_roles r
             WHERE r.tenant_id = t.id AND r.user_id = u.id), '{}'::text[])
           || CASE WHEN p.user_id IS NOT NULL THEN ARRAY['SUPER_ADMIN']::text[] ELSE '{}'::text[] END
         END
  FROM public.users u
  JOIN public.local_credentials c ON c.user_id = u.id
  LEFT JOIN public.platform_roles p ON p.user_id = u.id
  LEFT JOIN public.tenants t ON t.is_active AND (
       p.user_id IS NOT NULL
    OR EXISTS (SELECT 1 FROM public.tenant_memberships m
                WHERE m.tenant_id = t.id AND m.user_id = u.id AND m.is_active))
  WHERE u.is_active
    AND length(p_email) BETWEEN 3 AND 254
    AND lower(u.email) = lower(p_email)
  ORDER BY t.slug NULLS LAST;
END
$$;

-- Session resolve: the tenants a valid token may use, with the roles held in each.
CREATE OR REPLACE FUNCTION identity_session_resolve(p_token_hash text)
RETURNS TABLE(
  user_id uuid, email text, name text, cognito_sub text,
  is_platform_admin boolean, tenant_id uuid, tenant_slug text, tenant_name text, roles text[]
)
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
  PERFORM set_config('app.identity_function', 'on', true);
  UPDATE public.identity_sessions s SET last_seen_at = now()
   WHERE s.token_hash = p_token_hash AND s.revoked_at IS NULL AND s.expires_at > now();
  RETURN QUERY
  SELECT u.id, u.email::text, u.name::text, u.cognito_sub::text,
         (p.user_id IS NOT NULL), t.id, t.slug::text, t.name::text,
         COALESCE((SELECT array_agg(r.role::text ORDER BY r.role)
                     FROM public.tenant_user_roles r
                    WHERE r.tenant_id = t.id AND r.user_id = u.id), '{}'::text[])
           || CASE WHEN p.user_id IS NOT NULL THEN ARRAY['SUPER_ADMIN']::text[] ELSE '{}'::text[] END
  FROM public.identity_sessions s
  JOIN public.users u ON u.id = s.user_id AND u.is_active
  LEFT JOIN public.platform_roles p ON p.user_id = u.id
  JOIN public.tenants t ON t.is_active AND (s.tenant_scope IS NULL OR t.id = s.tenant_scope)
   AND (p.user_id IS NOT NULL
    OR EXISTS (SELECT 1 FROM public.tenant_memberships m
                WHERE m.tenant_id = t.id AND m.user_id = u.id AND m.is_active))
  WHERE s.token_hash = p_token_hash AND s.revoked_at IS NULL AND s.expires_at > now()
  ORDER BY t.slug;
END
$$;

CREATE OR REPLACE FUNCTION identity_session_create(
  p_user_id uuid, p_token_hash text, p_ttl_seconds integer, p_tenant_scope uuid
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
  PERFORM set_config('app.identity_function', 'on', true);
  INSERT INTO public.identity_sessions (user_id, token_hash, tenant_scope, expires_at)
  VALUES (p_user_id, p_token_hash, p_tenant_scope, now() + make_interval(secs => p_ttl_seconds));
END
$$;

CREATE OR REPLACE FUNCTION identity_session_revoke(p_token_hash text)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
  UPDATE public.identity_sessions SET revoked_at = now()
   WHERE token_hash = p_token_hash AND revoked_at IS NULL;
END
$$;

-- Administration authority for one tenant: 'PLATFORM' (super administrator), 'TENANT_ADMIN'
-- (active ADMIN member of that tenant) or NULL.
CREATE OR REPLACE FUNCTION identity_authority(p_actor uuid, p_tenant uuid)
RETURNS text
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
  PERFORM set_config('app.identity_function', 'on', true);
  IF EXISTS (SELECT 1 FROM public.platform_roles WHERE user_id = p_actor) THEN
    RETURN 'PLATFORM';
  END IF;
  IF EXISTS (SELECT 1 FROM public.tenant_memberships m
               JOIN public.users u ON u.id = m.user_id
               JOIN public.tenants t ON t.id = m.tenant_id
               JOIN public.tenant_user_roles r
                 ON r.tenant_id = m.tenant_id AND r.user_id = m.user_id
              WHERE m.tenant_id = p_tenant AND m.user_id = p_actor
                AND m.is_active AND u.is_active AND t.is_active AND r.role = 'ADMIN') THEN
    RETURN 'TENANT_ADMIN';
  END IF;
  RETURN NULL;
END
$$;

-- What each authority may grant. Tenant administrators grant tenant roles only; ADMIN is a
-- super administrator grant.
CREATE OR REPLACE FUNCTION identity_check_grant(p_authority text, p_roles text[])
RETURNS void
LANGUAGE plpgsql IMMUTABLE
AS $$
DECLARE
  allowed text[];
BEGIN
  IF p_roles IS NULL OR cardinality(p_roles) = 0 THEN
    RAISE EXCEPTION 'At least one role is required' USING ERRCODE = '22023';
  END IF;
  IF p_authority = 'PLATFORM' THEN
    allowed := ARRAY['CREATOR', 'SME_REVIEWER', 'VIEWER', 'ADMIN'];
  ELSIF p_authority = 'TENANT_ADMIN' THEN
    allowed := ARRAY['CREATOR', 'SME_REVIEWER', 'VIEWER'];
  ELSE
    RAISE EXCEPTION 'Administration requires the ADMIN role' USING ERRCODE = '42501';
  END IF;
  IF NOT (p_roles <@ allowed) THEN
    RAISE EXCEPTION 'Your role cannot grant one of the requested roles' USING ERRCODE = '42501';
  END IF;
END
$$;

CREATE OR REPLACE FUNCTION admin_create_member(
  p_actor uuid, p_tenant uuid, p_email text, p_name text,
  p_password_hash text, p_roles text[], p_primary text
) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
  authority text;
  target uuid;
  target_active boolean;
BEGIN
  PERFORM set_config('app.identity_function', 'on', true);
  authority := public.identity_authority(p_actor, p_tenant);
  PERFORM public.identity_check_grant(authority, p_roles);
  IF NOT EXISTS (SELECT 1 FROM public.tenants WHERE id = p_tenant AND is_active) THEN
    RAISE EXCEPTION 'Tenant not found' USING ERRCODE = 'P0002';
  END IF;
  SELECT id, is_active INTO target, target_active FROM public.users
   WHERE lower(email) = lower(p_email);
  IF target IS NULL THEN
    target := gen_random_uuid();
    INSERT INTO public.users (id, email, name, role, cognito_sub, is_active)
    VALUES (target, lower(p_email), p_name, p_primary::user_role, target::text, true);
    INSERT INTO public.local_credentials (user_id, password_hash)
    VALUES (target, p_password_hash);
  ELSIF NOT target_active THEN
    RAISE EXCEPTION 'This account is disabled' USING ERRCODE = 'P0001';
  END IF;
  INSERT INTO public.tenant_memberships (tenant_id, user_id, role, is_active)
  VALUES (p_tenant, target, p_primary, true)
  ON CONFLICT (tenant_id, user_id) DO UPDATE SET is_active = true, role = EXCLUDED.role;
  INSERT INTO public.tenant_user_roles (tenant_id, user_id, role, granted_by)
  SELECT p_tenant, target, r, p_actor FROM unnest(p_roles) AS r
  ON CONFLICT DO NOTHING;
  RETURN target;
END
$$;

CREATE OR REPLACE FUNCTION admin_set_member_roles(
  p_actor uuid, p_tenant uuid, p_user uuid, p_roles text[], p_primary text
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
  authority text;
  was_admin boolean;
  becomes_admin boolean;
BEGIN
  PERFORM set_config('app.identity_function', 'on', true);
  authority := public.identity_authority(p_actor, p_tenant);
  PERFORM public.identity_check_grant(authority, p_roles);
  IF NOT EXISTS (SELECT 1 FROM public.tenant_memberships
                  WHERE tenant_id = p_tenant AND user_id = p_user) THEN
    RAISE EXCEPTION 'Member not found' USING ERRCODE = 'P0002';
  END IF;
  was_admin := EXISTS (SELECT 1 FROM public.tenant_user_roles
                        WHERE tenant_id = p_tenant AND user_id = p_user AND role = 'ADMIN');
  becomes_admin := 'ADMIN' = ANY (p_roles);
  IF authority <> 'PLATFORM' AND (was_admin OR becomes_admin) THEN
    RAISE EXCEPTION 'Only a super administrator can change ADMIN roles' USING ERRCODE = '42501';
  END IF;
  IF was_admin AND NOT becomes_admin AND (
      SELECT count(*) FROM public.tenant_user_roles
       WHERE tenant_id = p_tenant AND role = 'ADMIN') <= 1 THEN
    RAISE EXCEPTION 'A tenant must keep at least one ADMIN' USING ERRCODE = 'P0001';
  END IF;
  DELETE FROM public.tenant_user_roles WHERE tenant_id = p_tenant AND user_id = p_user;
  INSERT INTO public.tenant_user_roles (tenant_id, user_id, role, granted_by)
  SELECT DISTINCT p_tenant, p_user, r, p_actor FROM unnest(p_roles) AS r;
  UPDATE public.tenant_memberships SET role = p_primary
   WHERE tenant_id = p_tenant AND user_id = p_user;
END
$$;

CREATE OR REPLACE FUNCTION admin_set_member_active(
  p_actor uuid, p_tenant uuid, p_user uuid, p_active boolean
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
  authority text;
  was_admin boolean;
BEGIN
  PERFORM set_config('app.identity_function', 'on', true);
  authority := public.identity_authority(p_actor, p_tenant);
  IF authority IS NULL THEN
    RAISE EXCEPTION 'Administration requires the ADMIN role' USING ERRCODE = '42501';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM public.tenant_memberships
                  WHERE tenant_id = p_tenant AND user_id = p_user) THEN
    RAISE EXCEPTION 'Member not found' USING ERRCODE = 'P0002';
  END IF;
  was_admin := EXISTS (SELECT 1 FROM public.tenant_user_roles
                        WHERE tenant_id = p_tenant AND user_id = p_user AND role = 'ADMIN');
  IF authority <> 'PLATFORM' AND was_admin THEN
    RAISE EXCEPTION 'Only a super administrator can change ADMIN members' USING ERRCODE = '42501';
  END IF;
  IF NOT p_active AND was_admin AND (
      SELECT count(*) FROM public.tenant_user_roles r
        JOIN public.tenant_memberships m
          ON m.tenant_id = r.tenant_id AND m.user_id = r.user_id AND m.is_active
       WHERE r.tenant_id = p_tenant AND r.role = 'ADMIN') <= 1 THEN
    RAISE EXCEPTION 'A tenant must keep at least one active ADMIN' USING ERRCODE = 'P0001';
  END IF;
  UPDATE public.tenant_memberships SET is_active = p_active
   WHERE tenant_id = p_tenant AND user_id = p_user;
END
$$;

CREATE OR REPLACE FUNCTION admin_set_member_password(
  p_actor uuid, p_tenant uuid, p_user uuid, p_password_hash text
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
  authority text;
BEGIN
  PERFORM set_config('app.identity_function', 'on', true);
  authority := public.identity_authority(p_actor, p_tenant);
  IF authority IS NULL THEN
    RAISE EXCEPTION 'Administration requires the ADMIN role' USING ERRCODE = '42501';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM public.tenant_memberships
                  WHERE tenant_id = p_tenant AND user_id = p_user) THEN
    RAISE EXCEPTION 'Member not found' USING ERRCODE = 'P0002';
  END IF;
  IF authority <> 'PLATFORM' AND EXISTS (SELECT 1 FROM public.tenant_user_roles
        WHERE tenant_id = p_tenant AND user_id = p_user AND role = 'ADMIN') THEN
    RAISE EXCEPTION 'Only a super administrator can reset an ADMIN password' USING ERRCODE = '42501';
  END IF;
  UPDATE public.local_credentials SET password_hash = p_password_hash, updated_at = now()
   WHERE user_id = p_user;
END
$$;

REVOKE ALL ON FUNCTION identity_login_lookup(text), identity_session_resolve(text),
  identity_session_create(uuid, text, integer, uuid), identity_session_revoke(text),
  identity_authority(uuid, uuid), identity_check_grant(text, text[]),
  admin_create_member(uuid, uuid, text, text, text, text[], text),
  admin_set_member_roles(uuid, uuid, uuid, text[], text),
  admin_set_member_active(uuid, uuid, uuid, boolean),
  admin_set_member_password(uuid, uuid, uuid, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION identity_login_lookup(text), identity_session_resolve(text),
  identity_session_create(uuid, text, integer, uuid), identity_session_revoke(text),
  admin_create_member(uuid, uuid, text, text, text, text[], text),
  admin_set_member_roles(uuid, uuid, uuid, text[], text),
  admin_set_member_active(uuid, uuid, uuid, boolean),
  admin_set_member_password(uuid, uuid, uuid, text) TO spine_api;

-- Existing memberships keep their role: every membership gets a matching tenant_user_roles row.
SELECT set_config('app.identity_function', 'on', true);
INSERT INTO tenant_user_roles (tenant_id, user_id, role)
SELECT tenant_id, user_id, role FROM tenant_memberships
ON CONFLICT DO NOTHING;
