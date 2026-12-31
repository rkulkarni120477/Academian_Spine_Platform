# Academian Spine Platform — Transformation Phases

Last updated: 2026-12-31.

This document consolidates the agreed transformation plan, decisions, phase
deliverables, validation results and remaining gates. Phases A–D are implemented
and locally validated. Live identity deployment/user migration remain separately
gated. Phase E requires explicit go-ahead.

## Scope and working rules

- Reference application: `Reference Code/stride-cre-spine-builder/`, read-only.
- Target application: `spine-platform/`. Implementation code belongs there;
  existing root applications remain untouched.
- Source precedence: confirmed user decisions, then the
  [architecture](architecture/Spine-Platform-Architecture.md), ADR-001 through
  ADR-009 in [docs/adr](adr/), then the [PRD](Spine-Platform-PRD.md).
  Unresolved conflicts must be raised rather than chosen silently.
- Architecture and ADR edits are proposals only unless separately authorized.
- Reference behavior is the functional parity oracle. Record differences in the
  [decisions log](../spine-platform/docs/DECISIONS-LOG.md).
- No commit, push, deployment or AWS resource creation without separate approval.
- Credentials belong in runtime secret handling and Secrets Manager references,
  never source code, images or configuration values. Local Compose uses a runtime
  secret file outside source control for PostgreSQL initialization.
- Finish each phase with tests and a short report covering changed files,
  results, deviations and questions. Wait for explicit go-ahead before the next.

## Confirmed architecture decisions

| Topic | Agreed decision |
|---|---|
| LangSmith | Self-hosted; no SaaS trace export. |
| AI providers | Bedrock by default; optional Ollama for the admin input generator only, per ADR-009. |
| Pilot agent stack | Build LangGraph during the pilot, overriding the PRD pilot exclusion. |
| Cognito | One user pool with tenant claims; PostgreSQL memberships remain authoritative for tenant roles and access. |
| Availability | Single-AZ application tasks and database; no HA, DR, replicas, failover or autoscaling. |
| Managed-service subnet requirements | Two-AZ subnets support ALB/RDS requirements; they do not add app or database replicas. |
| Job queue | PostgreSQL durable job queue, explicitly replacing the original SQS/retry-queue/DLQ requirement. |
| Crawler | Integrate into the shared backend image and execute in the worker, replacing the crawler Lambda requirement. |
| Generation Lambda | Retire only after worker parity tests pass; no completed-target fallback is planned. |
| Standards crosswalk, P8 | Ship disabled, as the architecture specifies. |
| Operator VPN | Network skeleton uses existing ACM mutual-TLS certificate references; VPN access grants no tenant authority. |

The target uses a static React/Next.js frontend on S3/CloudFront; a FastAPI modular
monolith and separate worker sharing one image on ECS Fargate; an internal ALB
behind API Gateway/Cognito JWT authorization and a VPC Link; PostgreSQL with
forced RLS, tenant keys and LangGraph checkpoints; and tenant-prefixed S3 objects
with presigned access. LangChain/LangGraph agents use typed tenant-bound tools,
receive no database credentials and propose changes for human approval. MCP will
be mounted on the API at `/mcp`. Hosting resources and integrations not yet built
remain deliverables of later phases, not deployed infrastructure.

## Phase status overview

| Phase | Purpose | Current status | Recorded validation |
|---|---|---|---|
| A | Baseline and parity harness | Implemented; user authorized B afterward | 21 Python tests passed; lint/format passed. |
| B | Repository and infrastructure skeleton | Implemented with user-approved reduced validation; user authorized C afterward | 43 cumulative Python tests and 1 frontend test passed; builds/checks below. |
| C | Data model and tenancy | Implemented; user authorized D afterward | 93 cumulative Python tests and 1 frontend test passed; real PostgreSQL 19 tests included. |
| D | Identity and access | Implemented and locally validated; awaiting go-ahead for E | 186 cumulative Python tests and 1 frontend test passed; Cognito JWT, live DB authorization/revocation and synthetic onboarding included. |
| E | Application and worker split | Not started; follows D | API/export parity, PostgreSQL job execution and crawler checks pending. |
| F | Agent platform | Not started; in pilot scope; follows E | Human-approved execution, tenant-bound agents, checkpoints and tracing checks pending. |
| G | MCP server | Not started; follows F | All 12 tools, tenant context and governed writes pending. |
| H | Frontend | Not started; follows G | Existing page/flow parity and Cognito client integration pending. |
| I | Hardening and cutover plan | Not started; follows H | Full regression/security/invariant checks and rollback planning pending. |

Python totals are cumulative at each checkpoint, not counts to add together.
Historical phase reports retain their original next-gate wording; the table above
and current decisions log describe present status.

## Phase A — Baseline and parity harness

**Planned work**

- Run reference national CSV/XLSX and 233-column CRE workbook export builders
  against fixed synthetic fixtures and store golden outputs.
- Record routes, response/request schemas, roles and capability grants as contracts.
- Keep reference execution offline and read-only.

**Delivered and validated**

- Added the harness, fixtures, original workbook artifacts, snapshots and provenance
  manifest under `spine-platform/parity/`.
- Captured 138 HTTP routes, 30 capabilities, all four roles and OpenAPI schemas.
- Fingerprinted 220 reference source/profile/template files.
- Compared CSV bytes exactly; compared stable workbook content/structure and CRE
  content hashes rather than variable ZIP timestamps.
- Preserved the CRE template's 5,287 formatted rows while distinguishing the three
  populated fixture data rows.
- Recorded five routes without the standard current-user dependency: `/`,
  `/health`, `/ready`, login and logout. These are reference observations, not
  approved target authorization exceptions.
- Validation: **21 passed in 105.07 seconds**, with no skips or failures;
  Ruff lint and formatting passed.

**Limits and handoff**

Passing A proves reference-baseline repeatability, not target-application parity.
Database-backed export eligibility/resolution, ownership authorization, runtime
responses and MCP tools still need later-phase coverage. Tests never refresh the
goldens automatically.

[Phase A report and file list](../spine-platform/docs/PHASE-A-REPORT.md)

## Phase B — Repository and infrastructure skeleton

**Planned work**

- Create target `spine-platform/backend/`, `spine-platform/frontend/`, `infra/`, `docs/` and root Compose.
- Provide one Dockerfile per app, with API/worker sharing the backend image.
- Author network infrastructure as CloudFormation or CDK and validate locally;
  do not deploy.

**Delivered and validated**

- FastAPI skeleton exposes explicit public liveness and denies newly registered
  business routes by default. The worker is idle and emits a heartbeat.
- Next.js produces a static application shell, served by unprivileged Nginx.
- Compose defines frontend, API, worker and PostgreSQL with isolated networks,
  localhost-only web/API ports, no published DB port and runtime secret handling.
- CloudFormation network generator/template covers a VPC, explicit subnet routing,
  one NAT, isolated data subnets, private AWS endpoints, security groups and VPN.
- Data subnets have no internet/default route. Security groups suppress implicit
  outbound access and use explicit rules; worker public HTTPS is the bounded
  exception for future validated crawling.
- SQS and Lambda resources/endpoints are omitted according to confirmed decisions.
- ALB, API Gateway/VPC Link, ECS services, the actual DB, application bucket and
  CloudFront distribution are not provisioned by this network-only skeleton.
- Validation: **43 cumulative Python tests passed in 58.70 seconds**;
  **1 frontend artifact test passed**. Frontend build, lint, typecheck and format,
  backend wheel, Ruff and Compose configuration checks passed. Project network
  policy checks reported zero findings, including unsafe-change mutation tests.

**Limits and handoff**

- User explicitly skipped installing missing cfn-lint and cfn-guard. Project
  structural tests are not AWS schema validation or Guard compliance evaluation.
- Docker daemon was unavailable: image builds, Nginx runtime and Compose startup
  were not verified. AWS account-aware validation and deployment did not run.
- The network template is approximately 62 KB: a future authorized deployment
  needs an approved S3 template URL or a split template rather than an inline body.
- Region/AZ inputs, certificates, log KMS key, bucket ARN and regional S3 prefix
  list require operational validation before deployment.

[Phase B report and file list](../spine-platform/docs/PHASE-B-REPORT.md) ·
[Network details](../spine-platform/infra/README.md)

## Phase C — Data model and tenancy

**Planned work**

- Add tenant ownership to tenant tables, backfill a default tenant and enforce
  forced RLS and composite foreign keys through Alembic.
- Add `TenantMembership`, `ActionProposal`, `ActionApproval` and `AuditEvent`.
- Prove cross-tenant reads fail even without application-level tenant filters.

**Delivered and validated**

- Frozen 47 reference ORM tables into a schema-only baseline. The target has
  51 tables after adding four new tables; `AuditEvent` extends the existing table.
- Classified 31 legacy tables as tenant-owned. Those tables and the four new
  ownership/governance tables have forced RLS; the global user directory has
  additional forced RLS and restricted column grants.
- Added default-tenant backfill, tenant-local natural uniqueness, composite
  relationship/membership FKs and optional SET NULL actions retaining tenant IDs.
- Preserved legacy role values through tenant memberships. Runtime roles cannot
  read credential hashes, legacy global sessions or the deprecated global role.
- Separated schema ownership, migration, API, worker, human approval and global
  reference-import privileges. Shared reference data stays read-only to runtime.
- Added transaction-local tenant/actor context and checks rejecting privileged or
  overlapping runtime roles; verified commit/rollback/pool reuse does not leak context.
- Added immutable proposal hashes, exact-change/actor approval binding,
  append-only audit/history and approved/PUBLISHED version-content guards.
- Verified an approved CRE mapping remains when a new draft is created, and
  parent-version locking prevents a content write racing with approval.
- Migration rejects schema/organization/type drift before backfill and does not
  automatically downgrade tenant isolation or drop historical data.
- Validation: **93 cumulative Python tests passed in 143.04 seconds**, zero skips;
  one upstream Starlette/AnyIO deprecation warning. C adds 50 tests, including
  46 real PostgreSQL cases. Frontend artifact regression: **1 passed**.
  Wheel/data packaging and Ruff checks passed for 27 Python files.

**Limits and handoff**

- Database tests used a separate disposable loopback-only PostgreSQL 19.0 cluster,
  which was stopped and removed. No existing database was migrated or accessed.
- Docker/PostgreSQL 17 and RDS remain unverified. Runtime TLS/Secrets Manager
  configuration was tested with a stub provider, not a live AWS secret or RDS.
- Baseline is ORM metadata, not production schema inspection or the entire legacy
  Alembic history. Existing-data adoption needs an authorized copy/export and
  reviewed schema/revision/organization mapping; no automatic stamping occurred.
- `TenantContext` is not authentication. Cognito identity proof and capabilities
  remain D; complete proposal execution/freshness/idempotency remains F.
- Strictly frozen versions require publication through separate human records.
  Regeneration copy-forward and pinned source/evidence lifecycle remain E/F.
- Legacy S3 keys are preserved; tenant-prefix object migration/access checks remain
  E/I. No business API or MCP routes were enabled in C.

[Phase C report and file list](../spine-platform/docs/PHASE-C-REPORT.md) ·
[Data model and migration runbook](../spine-platform/docs/DATA-MODEL.md)

## Phase D — Identity and access

**Status:** Implemented and locally validated. No deployment or real user
migration occurred; those require separate configuration and authorization.

**Delivered work**

- Validate Cognito JWTs for the selected single user pool and tenant claims.
- Resolve identity and tenant membership server-side; reject inactive memberships,
  invalid tenant selection and unauthorized roles/capabilities.
- Preserve CREATOR, SME_REVIEWER, ADMIN and VIEWER meanings, including ownership,
  assigned-review and restricted custom-role behavior.
- Exclude development identity bridges and bootstrap passwords from non-development
  builds; keep route authorization explicit and deny by default.
- Provide the verified-subject lookup/onboarding interface without exposing global
  credential fields or granting runtime schema ownership.
- Write the local-user-to-Cognito migration/onboarding plan. Actual migration
  requires an authorized roster/export without password hashes.

**Exit evidence:** JWT rejection/validation, tenant selection, membership/RBAC,
identity-bridge and credential-exclusion tests; reviewed migration plan and report.
Design reviewed API egress for Cognito JWKS retrieval without default outbound access.

**Implementation and validation results**

- Cognito access tokens are verified with a fixed issuer, public client, API scope,
  RS256 keys and signed tenant allowlist. JWT role/group claims grant no roles.
- Tenant hostname/header selection must agree with an active database membership.
  Per-request capabilities use the membership role and live restricted custom-role
  overlay; explicit resource policies preserve ownership and reviewer boundaries.
- Added authenticated `/api/v1/me` and `/api/v1/auth/logout`; unmarked routes remain
  denied even with valid tokens. Legacy password login and development bridges
  are absent. Logout revokes the current refresh family across tenants locally.
- Migration `0003_identity` adds private revocation storage and opaque subject
  text. API-only narrow functions retain tenant/actor checks; runtime user-column
  privileges and released Phase C migrations remain unchanged.
- Added a dry-run-first, migrator-only operator subject-binding tool and
  [Cognito migration plan](../spine-platform/docs/COGNITO-MIGRATION-PLAN.md).
  Only synthetic identities were used; no real account migration occurred.
- **186 cumulative Python tests passed in 551.89 seconds**, zero skips; two test
  dependency deprecation warnings. This adds 93 Phase D tests to C's 93 tests.
  Real database tests used disposable loopback PostgreSQL 19.0 and cleaned up all
  test-cluster directories afterward.
- **1 frontend static artifact test passed.** Ruff lint/format passed for all
  37 target Python files; backend wheel built and its identity package data was
  inspected. Runtime lock closure passed for 34 exact Windows/Linux Python 3.11 pins.
- No live Cognito, Secrets Manager, RDS, browser login or Docker execution was
  validated. Required access-token claim provisioning and fixed-destination JWKS
  egress are documented deployment gates; Phase B's API egress remains closed.
  No AWS resources, user invitations, commits or pushes were performed.

Details: [Phase D report](../spine-platform/docs/PHASE-D-REPORT.md) and
[identity design/runbook](../spine-platform/docs/IDENTITY-AND-ACCESS.md).

## Phase E — Application and worker split

**Status:** Not started; follows D.

**Required work**

- Port API behavior to the modular monolith while preserving reference routes,
  request/response contracts and export behavior, recording approved differences.
- Prepare ECS API/worker definitions using the same backend image. No actual
  deployment is authorized by phase implementation.
- Implement PostgreSQL job claiming, retries, terminal failure visibility,
  idempotency and stale-claim recovery; no SQS queues.
- Run generation and the integrated crawler in the worker. Validate public DNS/IP
  destinations before fetches and after every redirect; compare reference HTTP
  and redirect behavior before deciding whether TCP 80 egress is necessary.
- Establish version-pinned source/evidence lifecycles and preserve approved CRE
  mappings when generating a new version.
- Plan tenant-prefixed object storage and presigned access, preserving existing
  objects until a reviewed migration/cutover is authorized.
- Retire the generation Lambda only after worker parity passes; no retirement or
  AWS changes have yet occurred.

**Exit evidence:** Target/reference API and export parity, durable-job recovery,
crawler SSRF, source lifetime and approved-mapping preservation tests.

## Phase F — Agent platform

**Status:** Not started; in pilot scope and follows E.

**Required work**

- Build the LangGraph supervisor and generation, source/evidence, USMO
  normalization, catalogue-alignment and review-assistant specialists.
- Use typed tenant-bound service tools; agents receive no DB credentials or
  approve/publish/identifier-minting capabilities.
- Persist checkpoints in PostgreSQL through an explicitly migrated tenant-aware
  adapter; never allow unprotected provider-created checkpoint tables.
- Complete the proposal/approval/execution workflow: authenticated human authority,
  exact change, capability, tenant, resource, lifecycle, revision and one-time
  execution must be rechecked before commit.
- Use application-supplied authoritative candidates for USMO, standards, catalog
  IDs and URIs. Optional Ollama remains admin-input-generator-only.
- Implement self-hosted LangSmith with tracing redaction and controlled endpoints;
  validate its requirements against the single-instance/no-HA envelope.

**Exit evidence:** An agent cannot commit without a valid human approval; changed,
stale, reused or cross-tenant approvals fail. Verify candidate-only identifiers,
tenant-safe checkpoint resume and redacted self-hosted tracing.

## Phase G — MCP server

**Status:** Not started; follows F.

**Required work**

- Mount the reference MCP server on the API at `/mcp`, preserving all 12 tools.
- Enforce tenant selection, membership/capabilities and tenant-bound transactions
  on every call through the same domain services as REST.
- Preserve revision/concurrency guards and server-enforced human approval for
  agent writes/deletes; do not rely on a client/model confirmation alone.

**Exit evidence:** Tool-contract parity, authorization and cross-tenant read/write
rejection, approval checks and revision-conflict tests for all tools.

## Phase H — Frontend

**Status:** Not started; follows G. B delivered only a static shell.

**Required work**

- Preserve the reference Next.js pages, flows and role-specific behavior.
- Integrate Cognito login, tenant selection and the authenticated API client.
- Handle any approved error-envelope changes consistently.
- Keep approval/publication human actions; keep P8 disabled.
- Maintain compatibility with static S3/CloudFront hosting and prevent credentials
  or private tenant data from being embedded in build output.

**Exit evidence:** Login/logout and tenant switching, role-specific flows,
review/approval/export behavior, tenant isolation and frontend production checks.

## Phase I — Hardening and cutover plan

**Status:** Not started; follows H.

**Required work**

- Run the complete backend/frontend suite and target/reference export parity again.
- Verify isolation through UI, API, jobs, storage and all MCP tools.
- Complete the repository/image/config secret scan and report its results.
- Confirm each invariant below has passing tests or a documented check.
- Resolve or explicitly record all remaining deviations, validation gaps and
  operational prerequisites in the decisions log.
- Write the cutover plan under target docs, including identity/data/object
  migration, generation-Lambda retirement gates and rollback/reconciliation.
- Do not execute cutover, deploy, create AWS resources, commit or push without
  separate explicit approval.

**Exit evidence:** Full regression/security/invariant results and a reviewed
cutover/rollback document. Planning completion is not authorization to execute it.

## Invariants and current evidence

| ID | Required invariant | Current evidence / remaining gate |
|---|---|---|
| INV-1 | Tenant context on every tenant query; RLS blocks cross-tenant access even without filters. | C real-DB isolation and D identity lookup tests pass; full application/UI/MCP integration remains E/H/G. |
| INV-2 | Exactly 14 national columns; CRE matches the 233-column profile. | A golden builder tests pass; target adapters and DB-backed export parity remain E/I. |
| INV-3 | AI never approves, publishes or mints governed IDs; only humans create approvals. | C role/approval guards and D identity resolution pass; action-specific human approval and agent tools remain F. |
| INV-4 | Approved versions are immutable; changes create a new version. | C immutability, concurrent-approval locking and retained-mapping tests pass; regeneration/source lifecycle remains E/F. |
| INV-5 | Explicit, deny-by-default routes and security groups. | B network policy, C privileges and D explicit route/tenant/capability checks pass; full business/deployment enforcement remains E/I. |
| INV-6 | Agent business writes require human approval before commit. | C worker business writes denied; full approved execution and MCP enforcement remain F/G. |
| INV-7 | No credentials in source, images or config values. | Runtime references and context allow-lists implemented; complete secret scan remains I. No clean-repository claim is made yet. |
| INV-8 | No HA or DR; single-instance application/database target. | B topology checks pass; actual ECS/RDS placement and runtime verification remain unperformed. |
| INV-9 | Preserve CREATOR, SME_REVIEWER, ADMIN and VIEWER meanings. | A baseline, C membership backfill and D live membership/custom-role and resource-policy tests pass; business-route integration remains E. |

## Completion criteria

The transformation is complete only when:

- A–I are complete, or every open phase has a recorded reason in the decisions log.
- Target national and CRE exports match the reference baseline.
- Tenants cannot read or change each other's projects/spines, sources, jobs,
  exports or MCP data through any application surface.
- Agent-proposed changes cannot commit without authenticated human approval.
- The complete secret scan passes and its results are recorded.
- INV-1 through INV-9 each have passing evidence or a documented check.
- Every deviation and unresolved question is recorded; unrun validation is
  identified as unrun, not treated as a passing check.

## Current open gates

1. Explicit go-ahead for E. Real identity migration separately requires an
   authorized password-free roster, verified Cognito-subject mapping and configured
   pool/client; D supplies a tested dry-run-first operator interface and plan.
2. Docker image/runtime, PostgreSQL 17 and RDS verification remain outstanding.
3. cfn-lint/Guard were skipped at the user's request; project tests do not replace
   those checks or account-aware CloudFormation validation before deployment.
4. Region, resource names/sizing, runtime login roles/secrets, TLS CA, VPN
   certificates and KMS policies require operational configuration and validation.
5. Implement the reviewed fixed-destination Cognito JWKS egress path and trusted
   access-token tenant-claim provisioning, then verify the real pool's login,
   refresh/key rotation/logout behavior. Worker retry/recovery semantics, crawler transport parity,
   source/evidence lifecycle and tenant-prefix object migration remain later gates.
6. Self-hosted LangSmith prerequisites, tenant-aware checkpoint compatibility,
   agent execution authority and complete application parity remain unimplemented.

No reference code or existing database has been modified by A–D. No commit, push,
deployment or AWS resource creation has occurred. Detailed current decisions and
proposed architecture/ADR updates remain in the
[decisions log](../spine-platform/docs/DECISIONS-LOG.md).
