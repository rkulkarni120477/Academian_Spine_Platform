-- Master data: local development users (demo identities only, not the real roster).
--
-- Rows contain no password hashes. Login passwords are set afterwards by the
-- reference seed script, which hashes BOOTSTRAP_*_PASSWORD values from the
-- environment. Those values never appear in this file.
--
--   psql -h localhost -p 5432 -U postgres -d academian_spine_dev -f Database/seed/0100_dev_users.sql
--
-- Re-running this file is safe: existing rows are left unchanged.

INSERT INTO users (id, email, name, role, is_active, password_hash, cognito_sub)
VALUES
    ('11111111-1111-1111-1111-111111111101', 'creator@example.local', 'Demo Creator',      'CREATOR',      true, NULL, NULL),
    ('11111111-1111-1111-1111-111111111102', 'sme@example.local',     'Demo SME Reviewer', 'SME_REVIEWER', true, NULL, NULL),
    ('11111111-1111-1111-1111-111111111103', 'admin@example.local',   'Demo Admin',        'ADMIN',        true, NULL, NULL),
    ('11111111-1111-1111-1111-111111111104', 'viewer@example.local',  'Demo Viewer',       'VIEWER',       true, NULL, NULL)
ON CONFLICT (id) DO NOTHING;
