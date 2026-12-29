-- Create the local development database.
-- Run once as a PostgreSQL superuser, outside any transaction block:
--   psql -h localhost -p 5432 -U postgres -d postgres -f Database/schema/0001_create_database.sql
-- No credentials are stored here. Supply the password through PGPASSWORD or a prompt.

CREATE DATABASE academian_spine_dev;
