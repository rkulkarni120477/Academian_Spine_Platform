---
title: 'Recon: Existing Spine application discovery'
topic: 'Existing Spine application discovery'
sources: ["codebase", "corpus"]
ask: 'Inventory the existing Spine application and produce a cited feature-parity, identity, ambiguity, and architecture/security assessment for Checkpoint 1.'
status: complete
validation: normal
claims:
  verified: 8
created: '2026-12-28'
updated: '2026-12-28'
repository: 'Reference Code/stride-cre-spine-builder'
branch: 'main'
commit: '5d01a5b54ed8930022f04965188679d63a1101aa'
---

# Recon: Existing Spine application discovery

## Questions

1. What modules, screens/pages, API endpoints, business rules, workflows, background jobs, integrations, and data models exist in the read-only Spine application?
2. What user, role, permission, and authentication mechanisms exist, and what is evidenced about carrying them forward without exposing personal identifiers?
3. How does each evidenced feature map to the requested target structure, and should it be copied, adapted, or redesigned?
4. Which behaviors, requirements, or source artifacts are ambiguous, apparently dead, incomplete, or not verifiable, and which decisions need the user's direction?
5. What are the existing architecture's strengths, weaknesses, and security risks, and what evidence should inform the new architecture?

## 1. Application inventory

### Repository and runtime shape

The reference checkout is a separate, clean Git repository at `main`, commit `5d01a5b54ed8930022f04965188679d63a1101aa`. It has 924 tracked files (345 Python, 316 TypeScript/TSX, 178 Markdown, and other config, assets, and tests). Its actual application is a Next.js App Router/TypeScript frontend and a FastAPI backend using PostgreSQL, SQLAlchemy, and Alembic. The application factory mounts 15 REST routers, plus liveness/readiness/root endpoints; a static scan counted 135 route decorators across the included routers. This is a decorator count, not a promise of 135 unique runtime URL patterns. An independent verification pass initially counted 129; I reconciled that undercount against the 15 router imports and per-file counts below. (backend/app/main.py:45 (create_app) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/requirements.txt:4 (requirements) @ 5d01a5b54ed8930022f04965188679d63a1101aa)

### Screens and pages

The frontend has 24 `page.tsx` entrypoints:

| Route | Purpose |
|---|---|
| `/` | Career Spine dashboard, with metrics and filtering |
| `/login` | Email/password login |
| `/spines` | Spine list and status filtering |
| `/spines/new` | Create/edit Spine inputs, select or register sources |
| `/spines/[spineId]` | Spine detail, status and actions |
| `/spines/[spineId]/generate` | Generation progress/reasoning and retry |
| `/spines/[spineId]/editor` | Row editing, validation, row history |
| `/spines/[spineId]/crawl` | Source crawl/extract results |
| `/spines/[spineId]/sources` | Sources and evidence |
| `/spines/[spineId]/crosswalk` | USMO concepts and catalog crosswalk |
| `/spines/[spineId]/published` | Published read/export view |
| `/reviews` | Assigned SME review queue |
| `/reviews/[reviewId]` | SME review workspace and comments |
| `/library` | Reusable source library |
| `/library/[sourceId]` | Source detail, revisions and crawl data |
| `/admin/users` | User creation/activation/role assignment |
| `/admin/roles` | Custom role administration |
| `/admin/permissions` | Read-only permission catalogue |
| `/admin/ai-usage` | AI token/cost usage |
| `/admin/observability` | API request/error/latency view |
| `/admin/catalogs` | Catalog administration |
| `/admin/catalogs/[catalogId]` | Catalog versions/items |
| `/admin/usmo-registry` | USMO registry import/correction/lifecycle |
| `/admin/input-generator` | Admin-only, non-persistent input JSON generator |

Navigation role-gates administrative and review links in the UI; the backend still owns authorization. The USMO/catalog/crosswalk navigation is hidden by a frontend feature flag set to `false`, despite corresponding pages and backend routes being present. (frontend/components/sidebar.tsx:31 (NAV_ITEMS) @ 5d01a5b54ed8930022f04965188679d63a1101aa; frontend/lib/feature-flags.ts:7 (SHOW_USMO_CATALOG_CROSSWALK) @ 5d01a5b54ed8930022f04965188679d63a1101aa)

### REST API endpoint inventory

All listed application routes are under `/api/v1` unless noted. Counts below are source decorator counts. The endpoint-family descriptions enumerate the resources and operations; route functions and schemas are in the cited routers.

| Router (decorators) | Endpoint families |
|---|---|
| `auth` (3) | `POST /auth/login`, `/auth/logout`, `/auth/change-password` |
| `admin` (13) | `GET/POST /admin/users`, user detail/patch/password; roles list/create/detail/patch; permissions; AI usage list/detail; observability |
| `catalog` (26) | Read catalogs, versions, items, destinations; admin catalog create/update/binding/status; version create/update/activate/withdraw/discard; source artifact create/upload-complete/read/preview; import-job create/list/read/issues/commit/cancel |
| `crosswalk` (8) | Version/concept alignment reads, alignment create/delete, concept/alignment review and bulk review, candidate lookup |
| `crosswalk jobs` (6) | Enqueue USMO normalization or standards crosswalk, list selected catalogs/latest job, read/retry crosswalk jobs |
| `dashboard` (1) | `GET /dashboard/metrics` |
| `export` (3) | National export, CRE readiness, CRE export |
| `generation` (6) | Enqueue generation; generation status/reasoning; enrichment status/rerun; generation retry |
| `input_generator` (2) | Input-generator info and generated input JSON |
| `review` (9) | Assigned queue, version/review reads, comments, start, request changes, approve, publish |
| `source_library` (8) | Library list/create/upload/read/patch/delete/crawl and replace Spine bindings |
| `sources` (12) | Spine source create/list/read/delete; state-PDF; upload URL/complete; evidence create/list/read/delete |
| `spine` (24) | Spine create/import/list/read/delete; inputs/crawl summaries; SME assignment; version and row reads/history/create/update/clone/delete; subject delete; validation; submit review; clone version; unpack activity |
| `users` (2) | Current identity and SME directory |
| `usmo` (12) | Admin registry import/correction/lifecycle/replacement; registry and K12 subject reads; version-concept CRUD |

The direct operational routes are `/health`, `/ready`, and `/`. MCP is mounted separately when configured: it has 12 tools and OAuth/metadata/health custom routes. (backend/app/main.py:96 (create_app) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/main.py:112 (health) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/mcp_server/server.py:79 (build_server) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/mcp_server/server.py:152 (get_spine) @ 5d01a5b54ed8930022f04965188679d63a1101aa)

### Business rules and user workflows

1. A Creator creates/imports a Spine, sets pathway/course-level inputs, and binds or uploads source documents.
2. Generation is enqueued as a PostgreSQL job. A worker claims the job, calls Bedrock for selected course levels, parses/merges output, validates it mechanically, and persists a new version. K12 enrichment and USMO normalization/crosswalk work are separate queued/batched work.
3. Users edit rows with optimistic `content_revision` checks. Version clone preserves lineage; regeneration is guarded when CRE concepts/mappings are present, requiring explicit discard confirmation rather than silently losing those mappings.
4. Creator assigns an SME and submits for review. The assigned SME can start review, comment, edit within the review rules, request changes, or approve. Only an approved version with an approval record can be published; publication is a separate human API action.
5. Only approved/published versions are eligible for the national export; CRE readiness reports blocking/warning conditions, and CRE export uses a versioned profile/template and records reproducibility metadata.
6. Admins manage users/custom roles, USMO registry, catalogs and import lifecycle, AI usage, and observability.
7. The OAuth-protected MCP endpoint provides read/search/batch and write tools for external clients. Write tools carry revision guards and describe client confirmation; server-side approval enforcement for every MCP write/destructive action is not evident.

The persisted Spine lifecycle is `DRAFT → GENERATING → GENERATED → IN_REVIEW ⇄ CHANGES_REQUESTED → APPROVED → PUBLISHED`. Approved/published content is protected from ordinary mutation; the national CSV contract remains 14 columns. (backend/app/db/enums.py:21 (SpineStatus) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/review/service.py:325 (approve) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/review/service.py:429 (publish) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/generation/constants.py:16 (CSV_HEADER) @ 5d01a5b54ed8930022f04965188679d63a1101aa)

### Background jobs and integrations

- The Python generation worker polls PostgreSQL and claims one generation job at a time. It also processes enrichment batches, USMO normalization jobs, and standards-crosswalk jobs; it recovers stale work and persists failures. SQS/Lambda wake-up and remote crawler settings are optional around that worker path.
- Bedrock is invoked directly through `boto3`/the Bedrock runtime adapter. Source handling uses S3 presigned uploads, PDF/document extraction, and Crawl4AI/Chromium locally or through a crawler Lambda. The K12 credential flow also contains a keyless web-search path.
- AWS infrastructure/configuration references include PostgreSQL/RDS, S3, Bedrock, Cognito, Lambda, SQS, ECR, EC2/nginx, and S3/CloudFront frontend delivery. Azure Pipelines deploys to AWS. The local compose file runs PostgreSQL, API, and worker; it does not include the frontend.
- MCP uses OAuth 2.1/PKCE-style authorization and exposes 12 tools. The app can mount MCP with the API.
- `requirements.txt` includes FastAPI, SQLAlchemy 2.x, Alembic, boto3 and `mcp`; it does not list LangChain, LangGraph, or AgentCore packages. The existing agent-like behavior is implemented in domain services/workers rather than LangGraph graphs.
- The input generator is an exception to the Bedrock-only story: it supports an optional OpenAI provider in code, but the `openai` package is not in the backend requirements. This capability needs an explicit parity decision against the mandatory Bedrock target.

### Data model inventory

The application uses SQLAlchemy models and Alembic migrations over PostgreSQL:

| Area | Main persisted entities |
|---|---|
| Identity and authorization | `users`, `auth_sessions`, `custom_roles`, `custom_role_permissions`, `custom_role_assignments`; MCP OAuth clients, codes, access/refresh tokens |
| Spine authoring/versioning | `spines`, `spine_versions`, `spine_rows`, `spine_unpack_sessions` |
| Review and publication | `reviews`, `review_comments`, `approvals`, `publication_records` |
| Sources and evidence | Spine `sources`, `evidence`, `library_sources`, `library_source_revisions`, `spine_library_bindings`, version/evidence links |
| Generation and observability | `generation_jobs`, reasoning chunks, enrichment batches/logs, standards page/extract caches, `ai_usage`, API request logs, audit events |
| USMO and crosswalk | USMO registry entries/revisions/replacements, version concepts, concept members, alignments, crosswalk jobs, taxonomy nodes |
| Catalog and export | catalogs, catalog versions/items, source artifacts, import jobs/issues, CRE export reproducibility records |

`SpineRow` stores the legacy 14 national fields directly and keeps K12-specific/enrichment data in JSON fields. The 233-column CRE workbook is separately profile-driven. (backend/app/spine/models.py:35 (Spine) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/spine/models.py:183 (SpineRow) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/usmo/models.py:86 (UsmoRegistryEntry) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/catalog/models.py:73 (Catalog) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/tests/test_cre_template_contract.py:194 (test_07_all_233_columns_represented) @ 5d01a5b54ed8930022f04965188679d63a1101aa)

## 2. Users, roles, permissions, and authentication

### Roles and permissions

Four system roles are defined:

| Role | Preserved responsibilities |
|---|---|
| `CREATOR` | Create/edit owned Spines, manage sources, enqueue/retry generation, assign SMEs, edit crosswalk, publish owned approved Spines |
| `SME_REVIEWER` | Work assigned reviews, read and edit eligible assigned content during review, request changes/approve, review concepts/alignments |
| `ADMIN` | User/custom-role/catalog/USMO administration, broad Spine management and publish, AI usage and observability; does not automatically gain SME decision authority |
| `VIEWER` | Read published Spine/version/row content |

Custom roles are capability subsets based on Creator, SME Reviewer, or Viewer; they cannot be based on ADMIN. Known/unknown capabilities and inactive/mismatched grants fail closed. Role and permission definitions are server-side; the frontend role menu is not the authorization authority. (backend/app/db/enums.py:12 (UserRole) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/admin/catalogue.py:8 (ROLE_CATALOGUE) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/auth/capabilities.py:25 (CUSTOM_ROLE_ALLOWED_BASES) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/admin/models.py:30 (CustomRole) @ 5d01a5b54ed8930022f04965188679d63a1101aa)

### Authentication and user migration boundary

Users are database records with UUID, email, name, role, active flag, optional bcrypt hash, and optional Cognito subject. Login uses Cognito if configured; otherwise it uses bcrypt. Successful login issues an HS256 JWT tied to a server-side `auth_sessions` row; logout/revocation checks that row. The JWT may be carried as a bearer token or an HTTP-only `stride_session` cookie. The optional `X-Dev-User-Id` identity bridge is intended for development and production/staging configuration fails closed if it is enabled. Password minimum is 12 characters. Login rate limiting is per normalized email in process memory, so counters reset on restart and are not shared across API instances. (backend/app/users/models.py:19 (User) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/auth/service.py:70 (authenticate_login) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/auth/security.py:26 (validate_auth_runtime_settings) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/auth/rate_limit.py:1 (LoginRateLimiter) @ 5d01a5b54ed8930022f04965188679d63a1101aa)

There is runtime admin user management and a dev-only bootstrap script, but the checked-out source has no authorized production database export or Cognito directory snapshot. Therefore it does **not** establish the actual deployed user roster or account count. Preserve user IDs, email/name, active state, system roles, custom-role assignments/grants and Cognito subject mapping from an authorized source-of-truth export after approval. Password hashes/IdP credentials should not be copied or exposed through this report; password reset or identity-provider migration policy remains open. (backend/app/admin/router.py:98 (list_admin_users) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/scripts/seed_dev_users.py:86 (seed_dev_users) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/auth/cognito.py:104 (authenticate) @ 5d01a5b54ed8930022f04965188679d63a1101aa)

## 3. Feature parity matrix

Statuses are **proposed mappings**, not implementation authorization. `Copy` means preserve the externally observable contract/content; `Adapt` means preserve capability while reworking it for the target; `Redesign` means the current model is insufficient for the required target. No application code has been written.

| Existing capability | Reference evidence | Planned target location | Status |
|---|---|---|---|
| Login, logout, password change, user management | `backend/app/auth/`, `backend/app/users/`, `backend/app/admin/` | `backend/app/api/`, `backend/app/core/security.py`, `backend/app/db/` | Adapt |
| Four system roles, capability catalogue, custom role subsets | `backend/app/db/enums.py`, `backend/app/admin/catalogue.py`, `backend/app/auth/capabilities.py` | `backend/app/core/security.py`, authorization dependencies, `backend/app/db/models/` | Copy role semantics; adapt to tenant-scoped authorization |
| Dashboard, Spine list/detail/create/import/edit | `frontend/app/page.tsx`, `frontend/app/spines/`, `backend/app/spine/`, `backend/app/dashboard/` | `frontend/app/`; `backend/app/api/` and `backend/app/services/spine/` | Adapt |
| National 14-column Spine schema, prompt and mechanical validation | `backend/app/generation/constants.py`, `generation/assets/pathway-spine-generator.skill`, `backend/app/validation/`, `backend/app/export/contract.py` | `backend/app/services/generation/`, `backend/app/agents/`, assets/tests | Copy contract and golden prompt; adapt orchestration |
| Asynchronous generation, retry, reasoning, enrichment | `backend/app/generation/`, `backend/workers/generation_worker.py` | `backend/app/agents/`, `backend/app/services/`, PostgreSQL graph/job persistence | Adapt to LangGraph and PostgreSQL checkpointing |
| Sources, uploads, library, crawling/extraction, evidence | `backend/app/sources/`, `source_library/`, `evidence/`, `generation/source_pipeline.py`; matching frontend pages | `frontend/app/library`, Spine source pages; `backend/app/services/sources/` | Adapt; fix URL-fetch safety |
| Row editor, revision checks, history, clone and regeneration guard | `backend/app/spine/`, `backend/app/versioning/`, `backend/app/usmo/`; editor components | `frontend/app/spines/[spineId]/editor`; `backend/app/services/spine/` | Adapt; preserve approved mappings and no silent mutation |
| SME review, comments, approve, publish | `backend/app/review/`, `approval/`, `publishing/`; review pages | `frontend/app/reviews/`; `backend/app/services/review/` | Adapt; keep all decisions human-only |
| USMO authoritative registry and version concepts | `backend/app/usmo/`, `taxonomy/`; admin/crosswalk pages | `backend/app/services/usmo/`, PostgreSQL models/migrations, target admin pages | Adapt; authoritative IDs/data remain application-supplied |
| Catalog versioning/import/binding and alignment | `backend/app/catalog/`, `crosswalk/`; catalog pages | `backend/app/services/catalog/`, target crosswalk UI/API | Adapt |
| USMO normalization and standards crosswalk | `backend/app/crosswalk/normalizer.py`, `standards_crosswalk.py`, `jobs.py`; feature flag currently off | `backend/app/agents/` specialists plus `backend/app/services/crosswalk/` | Adapt; availability/scope needs decision |
| National export, CRE readiness and 233-column profile export | `backend/app/export/`, `backend/app/export/cre/`; export pages | `backend/app/services/export/`, versioned profile/template assets | Copy output contracts; adapt services and tenant filters |
| AI usage, audit, observability, dashboard metrics | `backend/app/ai_usage/`, `audit/`, `observability/`, `dashboard/` | `backend/app/services/`, database models, admin UI | Adapt |
| External MCP/OAuth tools | `backend/mcp_server/`, `backend/app/mcp_auth/` | `backend/app/api/` MCP endpoints/tools and `backend/app/agents/` | Redesign tenant enforcement and server-side human approval before writes/deletes |
| Admin input generator | `backend/app/input_generator/`, `frontend/app/admin/input-generator/` | `backend/app/agents/` or dedicated service; admin page | Adapt to Bedrock; decide whether optional OpenAI provider is retired |
| Current AWS/deployment topology and local compose | `infra/`, `azure-pipelines.yml`, `backend/Lambda/`, root compose | Root `docker-compose.yml`, `frontend/Dockerfile`, `backend/Dockerfile`, docs/runbook | Redesign for requested local three-container stack; keep HA/DR out of scope |
| Tenant isolation and agent tenant context | No existing tenant middleware/RLS; source library is explicitly application-wide | `backend/app/core/tenancy.py`, request/data-layer policies, RLS and graph state | Redesign (new capability required) |
| Automated tests | `backend/tests/`, frontend tests and E2E | `backend/tests/`, frontend tests, tenant/API/agent tests | Adapt and add required tenant-isolation coverage |

## 4. Ambiguities, unclear/dead behavior, and decisions

1. **Actual deployed user roster and password strategy.** Source code proves the schema and runtime admin capability, not the live roster. Which authorized database/Cognito export is the migration source, and should users retain Cognito or move to local token auth with reset invitations?
2. **Legacy `organization_id` schema.** The current Spine ORM has no mapped organization column, while tests say the `stride_test` database has a required `organization_id` column and manually populate it. Is this a stale/external schema artifact or a deployed schema constraint? Resolve before designing the migration/RLS rollout. (backend/tests/test_spine_phase1f.py:924 (test helper comment) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/spine/models.py:35 (Spine) @ 5d01a5b54ed8930022f04965188679d63a1101aa)
3. **Source-library sharing.** The source-library router says there is no tenant table and sources are visible to any caller with `sources.read`. Should the new library remain tenant-shared only, or support tenant-private and cross-tenant catalog data separately? (backend/app/source_library/router.py:1 (module docstring) @ 5d01a5b54ed8930022f04965188679d63a1101aa)
4. **USMO/catalog authority data.** Models and APIs support imports, but the inspected source alone does not establish the approved production registry/catalog payloads or their licensing/owners. Which authoritative files and initial versions are approved for migration?
5. **Crosswalk parity status.** The PRD labels standards crosswalk P8 pending, yet backend job endpoints/service/worker code exist; the frontend navigation flag is false. Is this an implemented-but-disabled capability, a partial experiment, or an approved feature to expose in the new app? (backend/app/crosswalk/jobs_router.py:220 (enqueue_standards_crosswalk) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/crosswalk/standards_crosswalk.py:126 (StandardsCrosswalkService) @ 5d01a5b54ed8930022f04965188679d63a1101aa; frontend/lib/feature-flags.ts:7 (SHOW_USMO_CATALOG_CROSSWALK) @ 5d01a5b54ed8930022f04965188679d63a1101aa)
6. **Input-generator provider.** Optional OpenAI is configurable in code although the required new platform specifies Bedrock; the OpenAI package is absent from dependencies. Should the new platform intentionally remove this option, or preserve it as an approved optional provider? (backend/app/input_generator/providers/__init__.py:10 (PROVIDERS) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/requirements.txt:4 (requirements) @ 5d01a5b54ed8930022f04965188679d63a1101aa)
7. **Architecture/deployment drift.** The ADR describes a lean EC2/FastAPI/worker MVP and labels itself Proposed; current repo configuration also includes Lambda, SQS, Cognito, a remote crawler and S3/CloudFront deployment. Which runtime components are in live use versus retained/experimental? (docs/reference/decisions/ADR-001-Lean-Modular-Monolith-MVP.md:1 (ADR-001) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/Lambda/crawler_handler.py:1 (handler) @ 5d01a5b54ed8930022f04965188679d63a1101aa; azure-pipelines.yml:94 (AWS env) @ 5d01a5b54ed8930022f04965188679d63a1101aa)
8. **MCP approvals.** MCP write tool descriptions request confirmation from the client, but the inspected API does not evidence a server-side approval record/interrupt for every external-agent write or destructive action. Should the new external client flow persist a user approval before executing each such tool? (backend/mcp_server/server.py:203 (commit_batch) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/mcp_server/server.py:258 (delete_subjects) @ 5d01a5b54ed8930022f04965188679d63a1101aa)
9. **Crawl URL safety.** The normal HTTP fetch helper checks public addresses, but the Crawl4AI path is invoked with a URL after only basic URL-shape validation; the remote Lambda also checks scheme/netloc but not public address. No exploit test was run. Is this path used in deployed environments, and should the new platform preserve crawling only after a shared SSRF-safe fetch guard? (backend/app/generation/source_pipeline.py:250 (_crawl4ai_text_local) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/generation/source_pipeline.py:412 (read_page) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/Lambda/crawler_handler.py:47 (_crawl) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/generation/k12.py:578 (_fetch) @ 5d01a5b54ed8930022f04965188679d63a1101aa)
10. **Other lifecycle/pending modules.** The PRD says P9 legacy backfill is not started, while the checked-in migrations include a P9 backfill-job migration and a later drop migration; the Spine model also supports two output profiles (`legacy-v1` and `k12-usmo-v2`). Should both output profiles remain first-class parity targets, and is legacy backfill intentionally excluded? (backend/app/spine/models.py:68 (output_profile) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/alembic/versions/a9b0c1d2e3f4_p9_legacy_backfill_jobs.py:1 (migration) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/alembic/versions/b0c1d2e3f4a5_drop_legacy_backfill_jobs.py:1 (migration) @ 5d01a5b54ed8930022f04965188679d63a1101aa)

## 5. Architecture and security assessment

### Strengths

- Modular FastAPI domain packages separate authoring, generation, sources, review, catalogs, USMO/crosswalk, export, audit, and admin.
- PostgreSQL/SQLAlchemy/Alembic provide a relational system of record; job claims and optimistic revisions support concurrency and recovery.
- Explicit capability-based RBAC, assigned-SME rules, bcrypt password hashing, server-backed revocable sessions, audit events, and input schemas are present.
- Human approval and publish are distinct server-side operations; CRE export readiness is deterministic and profile/template checks guard output.
- The national 14-column contract and golden prompt version/hash are protected by tests; model-authored identifiers are not the source of authoritative registry identity.
- Source, upload, PDF/page/character, catalog-import, and spreadsheet safety limits exist. The CORS allowlist is explicit rather than `*`.

### Weaknesses and security issues evidenced

- **Tenant isolation is absent.** No tenant resolver, tenant data layer, RLS policy, or agent tenant state is evidenced; source-library access is explicitly app-wide. This makes the current app unsuitable for untrusted multi-tenant deployment without redesign. The test-database `organization_id` mismatch adds schema uncertainty.
- **Potential SSRF gap:** user-provided source URLs reach Crawl4AI without the public-address check applied by the separate HTTP fetch path. The remote crawler Lambda likewise validates URL syntax but not routable address. Treat this as a code-path risk, not a demonstrated exploit.
- **MCP write/destructive confirmation is client-side described; server-side human-approval enforcement is not evident.** New agent tools must receive tenant-scoped data and require server-validated user approval before side effects.
- **Login limiting is process-local**, so limits reset on restart and do not coordinate across instances. Existing request-rate protection covers login but is not a shared/distributed throttle.
- **Credential posture:** no high-confidence AWS access-key ID, AWS secret assignment, or private-key pattern was found in a scan of the 924 tracked files; the reference checkout has no root or backend `.env`, and has a root `.env.example`. No source credential value was identified, so there is no exposed key to recommend rotating based on this scan. However, Azure Pipelines maps `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` from a variable group into deployment jobs; confirm whether those are long-lived keys and, if so, rotate/replace them with short-lived federation. The local compose database password is a development default and must not be reused outside local development. (azure-pipelines.yml:94 (DeployBackend env) @ 5d01a5b54ed8930022f04965188679d63a1101aa; docker-compose.yml:8 (db environment) @ 5d01a5b54ed8930022f04965188679d63a1101aa)
- **Provider inconsistency:** the main generation/crosswalk paths are Bedrock-backed, but input generator supports optional OpenAI configuration; `openai` is not installed in the tracked requirements.
- **Deployment/test gaps:** the repo has 70 backend `test_*.py` files and 81 frontend test/spec files, but the inspected Azure pipeline runs frontend install/build and deployment steps; no backend test, lint, or type-check gate was found. The existing frontend tests and backend tests do not supply the requested tenant-isolation tests.
- **Architecture drift:** code/config includes Lambda/SQS/Cognito/remote crawler paths in addition to the worker/compose model, while ADR-001 records a proposed lean topology. Current production usage is not established by this source inspection.

### Target-stack implications for Phase 2 (not decisions yet)

Keep the existing domain boundaries and PostgreSQL transaction semantics. Carry the 14-column national contract and approved workflow invariants forward unchanged. Add tenant resolution, database enforcement/RLS, tenant-aware library semantics, and tenant identity in graph state at each layer. Wrap Bedrock interactions in the mandated LangChain/LangGraph agent topology only after the domain/tool permissions and human approval interrupt are approved. Preserve single-instance deployment and explicitly exclude HA/DR, multi-region, replicas, failover, and backup automation as requested. Detailed data model, graph state/topology, RLS policy and ADR belong to Checkpoint 2.

### Credential finding

No actual credential value was identified by the high-confidence scan. A follow-up check also inspected the four tracked archive/skill files (`backend/app/generation.zip` with 64 entries, and three `.skill` archives) for the same patterns with no hits, and confirmed that the tracked root `.env.example` has empty AWS key fields and no secret values (its `ENABLE_DEV_IDENTITY_BRIDGE=true` default should be off outside local development). The tracked `.xlsx` workbooks were not scanned for embedded strings. The pipeline variable names above are references, not leaked values. This scan does not prove that external CI variable groups or runtime stores are safe; their configuration was not accessed.

## Open questions

- What approved source of truth can supply the actual user/Cognito roster and account migration attributes without exposing passwords?
- Is `organization_id` present in any deployed schema, and how does that schema relate to the requested tenant/RLS model?
- Which initial USMO and catalog datasets are authoritative and approved for import?
- Should hidden/partial standards crosswalk and the optional OpenAI input-generator provider be retained, disabled or removed?
- Which AWS execution paths are live (EC2 worker, Lambda/SQS, remote crawler, Cognito), and which are legacy/experimental?
- Must every external agent write tool use a server-side approval/interrupt?
- Is Crawl4AI reachable from production workloads, and what shared SSRF guard should apply before deployment?
- Does the user approve this feature parity scope and proposed Copy/Adapt/Redesign classification before Phase 2?

## Source appendix

- Reference repository snapshot: `5d01a5b54ed8930022f04965188679d63a1101aa` (`main`), clean at inspection.
- Calling requirements: `docs/Spine-Platform-PRD.md` (dated 2026-12-26).
- Method and limits: enumerated the 924 tracked reference files, counted frontend page entrypoints and mounted-router decorators, and inspected representative routers, domain services, models/migrations, tests, integrations, configuration, and deployment files. This is a targeted architecture/feature discovery, not a line-by-line audit of every tracked file or an inspection of deployed accounts, cloud settings, or external CI secrets.
