# Phase C data model and migration runbook

Phase D adds revision `0003_identity`: 52 total tables, with the new private global
`identity_token_revocations` store, and widens `users.cognito_sub` to text for opaque
Cognito subjects. The 51-table inventory below records the Phase C baseline.
The identity store contains user IDs, issuer/family fingerprints and timestamps,
never raw tokens. It has no direct runtime grants; only the API's narrow
actor/tenant-checked SQL functions can check or record revocation. It is identity
state rather than tenant content. See [IDENTITY-AND-ACCESS.md](IDENTITY-AND-ACCESS.md)
for the exact boundary, retention and deployment requirements. Phase C migrations
remain unchanged; operator onboarding uses the separate migrator login.

## Scope and ownership

The target has 51 tables: 47 reference tables plus `tenants`,
`tenant_memberships`, `action_proposals` and `action_approvals`. `AuditEvent` maps
the existing `audit_events` table with tenant ownership; it is not duplicated.
The frozen baseline contains schema definitions only, no exported user/business
data, passwords, password hashes or live credentials.

`backend/src/spine_platform/db/schema.py` is the exact ownership inventory:

- 31 legacy tenant-owned tables cover spines/versions/rows, source/evidence/library
  records, reviews, publication, CRE exports, concepts/alignments, jobs, reasoning,
  enrichment, usage/request logs and standards caches. They all gain required
  `tenant_id`, tenant-first uniqueness and composite tenant foreign keys.
- Ten platform reference tables contain catalogs, catalog versions/items/import
  records, taxonomy and the authoritative USMO registry/revisions/replacements.
  Runtime roles can read the seven candidate/reference tables; import artifacts,
  jobs and issues remain operations-only. Only the separate reference-import role
  can write shared reference data; it cannot read tenant business tables.
- Six identity/OAuth tables remain global. Runtime roles cannot read legacy
  sessions or OAuth credentials. The global users table has forced RLS exposing
  only users with membership in the selected tenant; runtime column grants omit
  `password_hash` and the deprecated global `role`. Identity resolution is Phase D.

The four new tables and 31 legacy tenant tables use `ENABLE` and `FORCE ROW LEVEL
SECURITY`. The users directory adds one more protected table. The national export
contract remains 14 columns; adding ownership to storage does not widen exports.
Catalog/USMO authority identifiers are retained, not generated or reconstructed.

`TenantMembership.role` preserves CREATOR, SME_REVIEWER, ADMIN and VIEWER. A user
may have different roles in different tenants. The old global user role is kept
only for baseline compatibility/backfill, not runtime authorization authority.

## Transactions and database roles

`TenantSession` requires a typed, immutable `TenantContext` with a validated tenant
UUID and optional actor UUID. Every transaction, including one reopened after
commit/rollback, establishes both IDs with transaction-local `set_config`.
Connection-pool reuse must not retain them. Missing context reads no tenant data;
malformed context fails rather than falling back to a default tenant.

This context is **not authentication**. Phase D must verify the Cognito subject,
tenant selection, active membership and capability before constructing it. The
API currently exposes no tenant business routes, and its default authorization
guard remains closed. Typed agent tools and MCP must not receive an Engine,
Session, credential or caller-selected tenant context.

`roles.sql` defines NOLOGIN group roles, never credentials:

| Group | Responsibility |
|---|---|
| `spine_schema_owner` | Own schema objects; never an application credential |
| `spine_migrator` | Separate migration identity may explicitly assume schema owner for DDL |
| `spine_api` | Tenant-scoped human application data operations; no approval insertion |
| `spine_worker` | Read tenant data; write proposals/audit and enumerated job/cache/telemetry state; no business-row commits |
| `spine_human_approver` | Separate trusted human-approval writer; no membership granted to API/worker roles |
| `spine_reference_importer` | Global reference import; no tenant data privileges |

Real login roles and their Secrets Manager references are separately provisioned
operational inputs. Group roles have no login passwords. Runtime tenant sessions
reject owner, superuser, bypass-RLS, role/database-creation/replication privileges,
reference-import identities and overlapping API/worker/human role membership.
Runtime roles cannot TRUNCATE tables, disable RLS or assume the owner/approver.

Only migrations may create schema objects. Do not use `metadata.create_all()` or
autogenerate against this baseline: it does not reproduce policies, triggers or
PostgreSQL's column-specific SET NULL actions. Alembic autogeneration is disabled.

## Governed records and frozen versions

Proposals are append-only. PostgreSQL computes their SHA-256 fingerprint over the
action, resource type/ID, expected revision and exact JSONB change. Approvals bind
tenant, proposal ID, hash, approved JSON change and authenticated transaction actor.
They require an active user/membership and the separate human-writer role. API and
worker roles cannot insert approval rows or spoof the role with `actor_kind`.
Audit, approval and publication history is append-only, including for ordinary
owner DML. Database administrators/migration owners remain trusted DDL operators.

Approved/PUBLISHED version records and their materialized rows, concepts, mappings,
members, evidence links and version-library bindings cannot be edited/deleted or
extended in place. Content writes lock the parent version to serialize against
concurrent approval. A new draft version can be created while retaining the old
approved mapping. Regeneration/copy-forward of mappings into the new version is
still Phase E/F work, not implemented by this migration.

The strict immutable-version rule differs from reference publication that updates
version metadata: later publication must use separate human publication records
and aggregate state, without rewriting a frozen version. All normal lifecycle,
assigned-review and action-specific capability checks still belong to D/E/F.
Approval records alone do not execute changes: stale-revision rechecks, one-time
execution, tool validation and human identity proof are Phase F gates. Pinned
source/evidence payload lifecycle must be checked before E enables their mutation.

## Migration chain and adoption boundary

1. `0001_reference` creates an empty target from the frozen reference ORM snapshot.
   A canonical JSON checksum prevents silent alteration of that baseline.
2. `0002_tenancy` checks the legacy table/column/type/nullability inventory before
   mutation, creates the reserved legacy-default tenant, backfills all tenant
   rows, and converts each legacy user role into default-tenant membership.
   It then installs NOT NULL, tenant FKs/uniqueness, composite relationship FKs,
   policies, triggers and role grants in the same transaction.

The default tenant UUID is an internal migration identifier, not a USMO/catalog
or standards identifier. No default tenant value remains on business columns:
new writes must supply ownership. Composite optional FKs use PostgreSQL's
`ON DELETE SET NULL (referencing_column)` so `tenant_id` remains populated.

This baseline was derived from ORM metadata, **not** a production database or the
entire legacy Alembic history. The known `organization_id` test-schema mismatch
is handled by rejecting drift, not guessing its mapping. Unknown/missing tables,
extra columns and changed types/nullability abort migration. Existing live DB
adoption requires an authorized copy/export, full constraint/index/trigger/default
comparison, organization mapping if present and separately reviewed revision
stamping. No automatic adoption/stamping or live data migration has occurred.

No automatic downgrade removes tenant isolation or drops historical data. A
reviewed rollback/export/rebuild plan is required; phase I supplies cutover planning.

## Operational invocation

Before an authorized migration, an operator must bootstrap roles against the
approved target, assign the migration login, and give the schema-owner group
ownership of the target database/schema. Bootstrap must be transactional. No
application role may inherit the migration, import or approval-writer privileges.

CLI migrations require `SPINE_MIGRATION_SECRET_ARN` and `SPINE_DB_CA_FILE` from the
environment. The secret contains username/password, host, port and dbname at
runtime; the code requires verified TLS (`sslmode=verify-full`) and hides SQL
parameters. No plaintext database URL/password is configured in source or images.
CA distribution, IAM/secret policies and login-role provisioning remain operational
prerequisites; this phase makes no AWS calls and creates no AWS resources.

After those prerequisites and separate authorization for the target database:

```powershell
.\backend\.venv\Scripts\python.exe -m alembic -c spine-platform/backend/alembic.ini upgrade head
```

The API/worker remain idle with respect to DB-backed business functionality until
their integration phases. Compose still supplies only the initialization owner
secret to PostgreSQL; it is never passed to API/worker. This phase does not
silently create production login roles or use the local owner as runtime identity.

## Real PostgreSQL tests

From the repository root:

```powershell
.\backend\.venv\Scripts\python.exe -B -m pytest -c spine-platform/pytest.ini spine-platform/backend/tests -q
```

Install the pinned backend requirements plus the parity/infra test requirements
in the selected development environment. PostgreSQL binaries must be installed;
set `SPINE_TEST_PG_BIN` if needed. Tests create their own cluster inside
`spine-platform/.local/pg-tests/`, bind only loopback on a free port and use only
synthetic fixtures. They migrate once into a disposable template, clone isolated
test DBs, stop the cluster and remove only their marked workspace directory.
They never connect to an existing PostgreSQL service, external database or AWS.

The test-only cluster uses local trust authentication to exercise distinct login
roles without credential files. It contains no production data, is loopback-only
and is destroyed after the run; this configuration is not a deployment option.
On Windows, process startup may require execution outside the restricted sandbox.
No test silently substitutes SQLite or skips real RLS verification.

Live execution here uses PostgreSQL 19.0. Compose's PostgreSQL 17 image remains
unverified because Docker's daemon is unavailable. SQL uses features available
in 17, but a passing PostgreSQL 19 run is not a PostgreSQL 17/RDS certification.
