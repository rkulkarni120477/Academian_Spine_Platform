-- Runtime database role for the platform API.
-- Non-owner, not superuser, no BYPASSRLS, so row-level security applies to every query.
--
-- Run once as a superuser. The password is passed in, never stored in this file:
--   psql -h localhost -p 5432 -U postgres -d postgres -v app_password="$env:APP_PW" -f Database/schema/0003_app_role.sql

\set ON_ERROR_STOP on

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'spine_app') THEN
        CREATE ROLE spine_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
END
$$;

ALTER ROLE spine_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD :'app_password';
