# Phase C: data model and tenancy

Status: implemented; final validation results below. Phase D has not started.

## Changed files

All changes are under `spine-platform/`:

- `backend/src/spine_platform/db/{__init__.py,schema.py,models.py,session.py}`:
  complete Core storage metadata, typed governed records and tenant transactions.
- `backend/src/spine_platform/db/{legacy_schema.json,roles.sql,security.sql}`:
  frozen reference schema, separated role privileges, forced RLS and data guards.
- `backend/alembic.ini`, `backend/alembic/env.py`, `script.py.mako`, and revisions
  `0001_reference_baseline.py`, `0002_tenant_isolation.py`.
- `backend/tools/capture_legacy_schema.py`: explicit offline, read-only schema capture.
- `backend/tests/{postgres_cluster.py,conftest.py,test_tenancy.py,test_governance.py,
  test_schema_guards.py,test_database_config.py}`.
- Backend dependency/package/Docker configuration; root `.env.example`, `README.md`;
  `docs/DATA-MODEL.md`, `docs/DECISIONS-LOG.md` and this report.

The 47-table baseline becomes 51 tables. Every tenant-owned table gains required
ownership and forced RLS. Tenant-relative relationships get composite FKs;
natural uniqueness is scoped to the tenant. User roles become memberships without
changing their meanings. Runtime roles cannot read credential hashes or global
legacy sessions, write shared authoritative reference data, insert approvals,
truncate tenant tables or assume schema ownership. Worker business writes are
denied; proposals and permitted system state are separate.

## Validation

- Full Python suite: **93 passed in 143.04 seconds**, zero skips; one upstream
  Starlette/AnyIO deprecation warning. Includes the Phase A goldens and B regressions.
- Phase C adds **50 backend tests**, including **46 real PostgreSQL cases** and
  four database-configuration unit cases; existing backend skeleton tests also pass.
- Real PostgreSQL 19 tests: unfiltered tenant reads, cross-tenant read/write/FK
  rejection, missing/malformed context, pool commit/rollback reuse, forced RLS
  for owners, role separation, default-tenant backfill, unchanged approved rows,
  organization/type drift rejection, exact-change approvals, append-only history,
  approved/PUBLISHED immutability and approved CRE mapping preservation.
- Backend wheel build: **passed**. Inspection confirms packaged frozen JSON/SQL
  files and absence of environment/private-key files. Dockerfile carries migrations;
  image startup is still unverified because the Docker daemon is unavailable.
- Ruff lint/format: **passed**, 27 Python files.
- Frontend static artifact regression: **1 passed**; frontend code unchanged.

The full suite was run with explicitly scoped collection:

```powershell
.\backend\.venv\Scripts\python.exe -B -m pytest -c spine-platform/pytest.ini spine-platform/parity spine-platform/backend/tests spine-platform/infra/tests -q
```

Tests use a separate disposable loopback-only cluster, not any existing database.
Windows required unsandboxed execution for PostgreSQL's restricted server token;
the cluster is stopped and only its marked test directory is removed afterward.
The final run left zero disposable cluster directories. No existing database was
accessed. Production TLS/Secrets Manager behavior is configuration-tested with a
stub provider; no AWS secret retrieval or RDS connection occurred.

## Deviations, limits and remaining gates

- Schema baseline is reference ORM metadata, not a live production schema or
  replay of the full old Alembic chain. Existing-data adoption requires an
  authorized export/copy and separately reviewed schema/revision mapping.
- Tenant fields have no fallback default after backfill. Global authoritative
  catalogs/USMOs remain read-only to runtime roles; identity/OAuth state stays global
  and restricted. Standards caches become tenant-private.
- Approved version status/metadata is frozen too. Later publication must append
  human publication records without modifying a frozen version. Generation and
  mapping copy-forward into new versions remain E/F, not claimed as complete.
- Database human-writer separation and exact-change binding are implemented;
  Cognito identity proof, action-specific authorization and approval-before-change
  execution remain D/F. `TenantContext` itself never authenticates a caller.
- Version-pinned source/evidence mutation lifecycle and complete business services
  remain E/F. No new business API/MCP routes were enabled.
- Local tests ran on PostgreSQL 19.0; Docker/PostgreSQL 17 and RDS execution remain
  unverified. Docker daemon and CloudFormation-validator limits from B remain.
- The full repository/image/config secret scan remains Phase I. No real credentials
  or user roster were copied. No existing DB, reference code, architecture/ADR,
  root application, AWS resource or deployment was changed. No commit/push occurred.

## Next gate and proposed document changes

Await go-ahead for Phase D. The authorized user/Cognito roster and onboarding
mapping remain prerequisites for actual identity migration; no password hashes
will be copied. Proposed architecture/ADR clarifications: exact table ownership,
separate human-writer credentials, strict immutable publication records and the
legacy-schema adoption preflight. Source documents were left unchanged.
