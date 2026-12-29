# User roster export (Phase 1 / Phase 3 input)

**Status: demo roster only. Not the real user roster.**

- Source: local PostgreSQL 19 on `localhost:5432`, database `academian_spine_dev`.
- The database was created for this work. It holds the reference schema (Alembic head `0a1b2c3d4e5f`) and the four accounts from `backend/scripts/seed_dev_users.py`. Those accounts are `*@example.local` demo identities.
- `users-export.csv` contains id, email, name, role, active flag, and whether a Cognito subject exists. It excludes password hashes and Cognito subject values.
- `custom-roles.csv` is empty. No custom roles exist in this database.

The real roster still needs an authorized export from the live system. Until then, Phase 3 auth work can only use these demo accounts.
