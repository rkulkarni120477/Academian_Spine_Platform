# Database scripts

Scripts for the Academian Spine Platform's PostgreSQL database. This folder sits beside `frontend/` and `backend/` at the repository root.

**Status:** the development schema is captured here, and the dev users are the only master data so far. The real user roster is still needed before Phase 3 auth work.

## Layout

| Path | Purpose |
|---|---|
| `schema/0001_create_database.sql` | Creates the development database. Run once as a superuser. |
| `schema/0002_schema.sql` | Schema-only dump of `academian_spine_dev` at the reference Alembic head `0a1b2c3d4e5f`. 48 tables, no data, no secrets. |
| `seed/0100_dev_users.sql` | Four demo users with no password hashes. Idempotent. Reference dev database only. |
| `schema/0003_app_role.sql` | Creates the non-superuser runtime role `spine_app` (no `BYPASSRLS`). Password passed as a variable. |
| `schema/0004_create_platform_databases.sql` | Creates `academian_platform_dev` and `academian_platform_test` for the new platform. |

The new platform's tables come from its Alembic migrations (`backend/alembic/`), not from these SQL files. The `0002` dump describes the reference demo database.
| `roster/` | Export of the users table with hashes excluded. Reference only. Lives in `docs/roster/`. |

## Apply order

```powershell
$env:PGPASSWORD = '<set in your own shell, never committed>'
$psql = 'C:\Program Files\PostgreSQL\19\bin\psql.exe'
& $psql -h localhost -p 5432 -U postgres -d postgres       -f Database/schema/0001_create_database.sql
& $psql -h localhost -p 5432 -U postgres -d academian_spine_dev -f Database/schema/0002_schema.sql
& $psql -h localhost -p 5432 -U postgres -d academian_spine_dev -f Database/seed/0100_dev_users.sql
Remove-Item Env:PGPASSWORD
```

To set login passwords, run the reference seed script with `BOOTSTRAP_*_PASSWORD` set in the environment (12+ characters each). See `Reference Code/stride-cre-spine-builder/backend/scripts/seed_dev_users.py`. Do not write the passwords into this folder.

## Notes

- The schema dump is the source of truth for the dev database. Phase 3 will replace it with SQLAlchemy models and Alembic migrations, which are the target for the new backend.
- Offline Alembic SQL generation does not work for this migration history, because some migrations read data. Use the live dump instead.
- The reference's `organization_id` mismatch (see the discovery report, ambiguity 2) is not present in this dump. The dump reflects the ORM models the reference app uses.
- Never commit a file here that contains a password, hash, or Cognito subject value.
