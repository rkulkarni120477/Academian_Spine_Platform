-- Databases for the new platform (separate from the reference demo database).
-- Run once as a superuser, outside any transaction block:
--   psql -h localhost -p 5432 -U postgres -d postgres -f Database/schema/0004_create_platform_databases.sql

CREATE DATABASE academian_platform_dev;
CREATE DATABASE academian_platform_test;
