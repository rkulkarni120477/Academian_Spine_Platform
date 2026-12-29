---
title: "Academian Spine Platform — Architecture Spine"
template: arch-spine
version: 1.0.0
status: draft
created: 2026-12-28
updated: 2026-12-28
mode: freeform
sources:
  - ../Spine-Platform-PRD.md
  - ../../_bmad-output/research-existing-spine-application-discovery/research-existing-spine-application-discovery.md
companions:
  - ../adr/ADR-001-modular-monolith.md
  - ../adr/ADR-002-tenant-isolation.md
  - ../adr/ADR-003-tenant-context-and-rbac.md
  - ../adr/ADR-004-global-reference-data.md
  - ../adr/ADR-005-langgraph-and-bedrock.md
  - ../adr/ADR-006-human-approval.md
  - ../adr/ADR-007-single-instance-envelope.md
  - ../adr/ADR-008-target-stack-and-contract.md
  - ../adr/ADR-009-optional-ollama-provider.md
---

# Academian Spine Platform — Architecture Spine

## Table of Contents

- [Context and inherited invariants](#context-and-inherited-invariants) — requirements and boundary
- [Design paradigm and boundaries](#design-paradigm-and-boundaries) — services, data ownership, tenancy
- [AI and probabilistic boundaries](#ai-and-probabilistic-boundaries) — LangGraph topology and tool limits
- [Invariants and decisions](#invariants-and-decisions) — binding architecture decisions
- [Consistency conventions](#consistency-conventions) — shared defaults
- [Stack](#stack) — target technologies and version policy
- [Structural seed and operations](#structural-seed-and-operations) — repository, runtime and core entities
- [Contract index](#contract-index) — shared future contracts
- [Capability map](#capability-map) — domain capability ownership
- [Explicitly deferred decisions](#explicitly-deferred-decisions) — owners and triggers
- [Open questions](#open-questions) — checkpoint approvals and unresolved requirements

## Context and inherited invariants

This document is the proposed build contract for the single Academian Spine Platform application. It derives product behavior from the [Spine Platform PRD](../Spine-Platform-PRD.md) and the [Phase 1 discovery report](../../_bmad-output/research-existing-spine-application-discovery/research-existing-spine-application-discovery.md). The PRD is a reverse-engineered description of the reference application; adopted ADRs record the approved platform overrides.

The repository has no initiative ticket tree or parent architecture spine. The product PRD sets a 600-second K12 genesis-generation budget but no numeric throughput target, general API latency SLO, per-tenant inference budget, or agent-evaluation pass threshold. The architecture preserves the 600-second bound and does not invent other numeric targets. The product owner must set missing budgets before a production performance or spend gate can pass.

| ID | Inherited invariant |
|---|---|
| `INV-1` | Every tenant-owned read and write is isolated by a server-resolved tenant context; a tenant selector alone never grants access. |
| `INV-2` | The national Spine export stays at exactly 14 columns. |
| `INV-3` | AI never approves or publishes content and never mints USMO, standard, catalog, or URI identifiers. |
| `INV-4` | The system never silently mutates an APPROVED or PUBLISHED version or discards approved CRE mappings during regeneration. |
| `INV-5` | Every route has explicit authorization and denies by default. |
| `INV-6` | Every agent-initiated business-data write or destructive action requires an authenticated human approval before commit. |
| `INV-7` | AWS credentials never enter source, frontend code, logs, or committed files. Local static credentials, if used, live only in `backend/.env`; production workloads use an assigned IAM role where available. |
| `INV-8` | Deployment design excludes disaster recovery, high availability, multi-region, replicas, failover, and backup automation. A single instance is acceptable. |
| `INV-9` | The existing system roles and their capability meaning remain recognizable; tenant membership scopes their authority. |

The source proves application behavior, not the deployed user roster, identity-provider configuration, production database shape, AWS account settings, or CI secret values. Phase 1 found a legacy `organization_id` test-schema mismatch; migration design must resolve that before applying tenant migrations.

## Design paradigm and boundaries

### Paradigm and dependency direction

Use a modular monolith with a separate background worker process built from the backend image. FastAPI owns the public application API and authorization boundary. Domain services own state transitions and business writes. LangGraph coordinates bounded AI proposals; it does not own domain data or grant authority. PostgreSQL is the system of record and RLS is the final tenant-data guard. S3-compatible object storage holds uploaded source binaries and generated exports; Bedrock is the only model provider for generation, crosswalk and agent work. The one exception is the admin input generator, which may use an optional local Ollama provider under ADR-009.

```mermaid
flowchart LR
    Browser[Next.js browser] -->|HTTPS, user token, tenant subdomain| API[FastAPI API]
    External[MCP client] -->|OAuth token, tenant header| API
    API --> Auth[Identity and authorization]
    API --> Services[Domain services]
    Services --> DB[(PostgreSQL: RLS data, jobs, LangGraph checkpoints)]
    Services --> Objects[(Tenant-scoped object storage)]
    Services --> Queue[PostgreSQL job claim]
    Worker[Backend worker] --> Queue
    Worker --> Graph[LangGraph supervisor and specialists]
    Graph --> Tools[Typed, tenant-bound service tools]
    Tools --> Services
    Graph --> Bedrock[Amazon Bedrock inference]
    Graph -->|validated proposal| DB
    Human[Authorized human] -->|approve proposal| API
```

Only the API and worker may access PostgreSQL. The frontend never receives AWS credentials and never connects to PostgreSQL. Agents receive no database credentials and invoke typed service tools. The database role used by the API and worker does not own tenant tables and does not have `BYPASSRLS`.

### Ownership boundaries

| Boundary | Owns |
|---|---|
| Identity and tenant access | Global user identity, signed token and revocable session, tenant membership, membership-scoped system/custom roles, tenant resolution, authorization decisions |
| Spine domain service | Spine lifecycle, immutable version lineage, rows, review assignment and revision checks |
| Source/evidence service | Tenant-private source metadata, object keys, evidence, source-to-Spine bindings and extraction state |
| Reference-data service | Platform-owned USMO registry and catalog snapshots; tenant APIs read them but cannot mutate them |
| Generation and agent service | Jobs, LangGraph state/checkpoints, model routing, proposal validation and human approval coordination |
| Review and publication service | Human review, comments, approval records and publication; no agent receives approve/publish capability |
| Export service | National 14-column export, CRE readiness, versioned CRE workbook and reproducibility records |
| Audit/operations | Tenant-scoped business audit events, platform reference-data import audit, health and cost/latency telemetry |

Domain services may depend on shared identity, tenancy, audit and persistence modules. The reverse dependency is prohibited: identity, tenancy and persistence do not import domain routers or agent prompts. REST and MCP adapters call the same authorization and service layer.

### Tenant model and request boundary

Browser requests resolve tenant context from a verified subdomain; API/MCP requests use an explicit tenant header. Both are selectors, not credentials:

1. Authenticate the user or MCP client.
2. Resolve the tenant from an allow-listed subdomain or explicit tenant header. If both are present, reject a mismatch.
3. Verify active membership and requested capability for the resolved tenant.
4. Start a database transaction and set the tenant ID using transaction-local database context.
5. Apply service-level tenant predicates and PostgreSQL RLS; clear context automatically at transaction end.

Use a shared PostgreSQL schema with non-null `tenant_id` on tenant-owned data. Apply `FORCE ROW LEVEL SECURITY` policies to tenant tables. Missing tenant context returns no tenant rows and cannot insert tenant-owned data. Use composite tenant/entity foreign keys so a valid ID from another tenant cannot satisfy a relationship. Use a separate non-owner migration role for schema changes. These are proposed implementation contracts; validate the selected SQLAlchemy session and connection-pool behavior in Phase 3.

Global reference data is held in platform-owned tables with read-only privileges for tenant application roles. A trusted operations/import process is the sole writer. Tenant-owned `Source` and library records are private by default. Source and library records are shared only within their owning tenant. No source or library record is readable across tenants, and there is no global publication path for tenant data.

`User` is a global identity. `TenantMembership` joins a user to a tenant and carries that tenant's existing system role or a permitted custom-role assignment. A user may have memberships in multiple tenants; every request and graph invocation selects and verifies exactly one. `ADMIN` manages data and memberships only in its tenant. Trusted reference-data import credentials cannot access tenant-owned Spine data.

Tenant identity must be present in job records, object-storage key prefixes, audit context and LangGraph state/checkpoints. The graph loader must revalidate the user's membership and tenant before it reads a checkpoint or resumes work. The model cannot set, change, or infer tenant identity.

### Core data ownership

| Scope | Core entities |
|---|---|
| Global identity | User |
| Tenant control plane | Tenant, TenantMembership, custom roles and grants |
| Tenant business data | Spine, SpineVersion, SpineRow, Source, SourceRevision, Evidence, Review, Comment, ReviewApproval, Publication, GenerationJob, ActionProposal, ActionApproval, AuditEvent |
| Tenant agent state | LangGraph checkpoint and task metadata, keyed and protected by tenant context |
| Platform reference data | USMO registry/revisions/replacements, Catalog/CatalogVersion/CatalogItem |
| Tenant references to global data | VersionConcept and Alignment, each referencing only candidate IDs from the global registry/catalog |
| Export artifacts | Tenant-owned export/reproducibility record; binary object key scoped to tenant |

No lower-level column inventory or migration is specified here. Phase 3 owns concrete SQLAlchemy models, constraints, Alembic migrations and RLS policy tests.

## AI and probabilistic boundaries

### Proposed topology

Use one LangGraph supervisor/router with domain specialists. Deterministic routing and service authorization choose the allowed work; an LLM may classify intent and propose content but cannot grant permissions or select a tenant.

| Graph component | Responsibility | Permitted tools | Prohibited authority |
|---|---|---|---|
| Supervisor/router | Route a request to one specialist and maintain task state | No domain writes; validated task dispatch | Tenant selection, authorization, approval or publication |
| Spine generation specialist | Draft rows from approved inputs and tenant-scoped evidence | Read authorized Spine inputs/sources; produce a proposal | Commit a version or change approved content |
| Source/evidence specialist | Summarize or extract tenant-owned source content | Tenant-scoped source/evidence reads; propose evidence links | Fetch unvalidated URLs or expose other tenants' sources |
| USMO normalization specialist | Recommend concepts from active registry candidates | Read global active USMO candidates and authorized version rows | Mint or modify registry IDs or commit concepts |
| Catalog alignment specialist | Recommend alignments from supplied catalog candidates | Read global active catalog candidates and tenant version concepts | Mint catalog IDs/items or commit alignments |
| Review assistant | Summarize assigned review content and suggest questions | Read only an assigned review visible to the caller | Start/approve a review, request changes, or publish |

The reference PRD marks standards-crosswalk generation P8 as pending. Keep that capability disabled until product confirms its parity scope and approved candidate data. Catalog import, registry lifecycle changes, approval and publication remain deterministic human/admin workflows; do not create an agent for those authority-bearing actions.

### State, retrieval and tool contract

LangGraph state contains a trusted, immutable `tenant_id`, authenticated `actor_id`, validated role/capability snapshot, task and graph version, authorized resource IDs, user input, tenant-filtered evidence references, candidate IDs, validated proposal, server-owned approval status and failure/status metadata. The model cannot set approval status. Do not place passwords, AWS credentials, raw auth tokens or unnecessary PII in graph state or trace attributes.

Every tool receives a server-created tenant context; no tool accepts tenant identity from model-generated arguments as authority. Each read applies membership/capability checks and tenant filters before retrieval. Each candidate lookup uses only the global reference tables or tenant data authorized for that actor. Each tool validates candidate IDs against the current database state before returning or proposing them.

The backend worker persists LangGraph checkpoints in PostgreSQL. A tenant-aware checkpoint adapter must scope checkpoint reads, writes and resume operations to the resolved tenant; the precise checkpointer schema/extension is a Phase 3 compatibility decision. Never rely on a tenant-prefixed `thread_id` alone as the isolation boundary.

### Human approval and deterministic control

An agent produces a typed proposal and validation findings. A server-side approval record binds the authenticated human, tenant, proposed action, affected resource, expected revision and proposal hash. The domain service commits the business mutation only after it verifies the approval and rechecks authorization, tenant, current revision and lifecycle state. A stale or changed proposal requires a new approval. Agent tools cannot approve, publish, delete, or directly commit a domain change.

System-owned job status, audit and graph-checkpoint writes are performed by deterministic backend code, not by an agent tool. The architecture interprets the human-approval invariant as applying to agent-initiated business-data mutations; this interpretation is explicit for checkpoint review because a literal approval requirement for every internal persistence write would prevent jobs and checkpointing from operating.

Deterministic validators remain authoritative for the 14-column contract, schema/enums, ID uniqueness, allowed registry/catalog candidates, revision checks, lifecycle transitions, export eligibility and approved-mapping preservation. If Bedrock is unavailable or its output fails validation, mark the job/proposal failed or needs-human-review and show the error. Never convert failure into success-shaped output or silently commit a fallback.

Keep the Bedrock model ID configurable by agent and environment. Set maximum output tokens explicitly, bound request timeouts/retries, redact sensitive trace fields, and record tenant, agent, model, token count, latency and outcome for attribution. No exact model ID, region, inference profile, numeric loop cap, quality threshold or per-tenant spend limit is selected in this spine. Configure measurable hard caps and regression-evaluation thresholds before enabling production agent jobs.

## Invariants and decisions

### AD-1 — Modular monolith `[PROPOSED]`

- **Binds:** all capabilities in this architecture.
- **Prevents:** independently implemented APIs, workers and agents from duplicating business rules or owning conflicting copies of domain state.
- **Rule:** the FastAPI API and worker use one backend package and one domain-service layer; the worker is a separate process, not a separate domain service.
- **Why:** the scope has several coupled capabilities but no evidence requiring microservices or a distributed event platform.
- **ADR:** [ADR-001 — modular monolith](../adr/ADR-001-modular-monolith.md).

### AD-2 — Shared-schema tenant isolation `[PROPOSED]`

- **Binds:** all tenant-owned records, REST/MCP requests, background jobs, object keys and graph state.
- **Prevents:** a tenant selector, unscoped query, stale pooled connection or agent resume from crossing tenant boundaries.
- **Rule:** place non-null `tenant_id` on tenant-owned records; resolve membership before opening a tenant transaction; set transaction-local context; enforce tenant filters in services and forced PostgreSQL RLS; use composite tenant/entity foreign keys; scope checkpoint access through a tenant-aware adapter.
- **Why:** one PostgreSQL system of record and shared operational model satisfy the requested default with fewer deployment and migration paths than per-tenant databases.
- **ADR:** [ADR-002 — tenant isolation](../adr/ADR-002-tenant-isolation.md).

### AD-3 — Dual tenant selectors, membership-scoped authority `[ADOPTED]`

- **Binds:** browser, API and MCP requests.
- **Prevents:** trusting a host/header value as authorization or allowing an authenticated user to select an unrelated tenant.
- **Rule:** use a verified tenant subdomain for browser requests and an explicit tenant header for API/MCP; verify membership and capabilities for either selector; reject conflicting selectors; keep the existing four role meanings but assign them through tenant membership.
- **Why:** the approved request contract combines host-derived browser context with explicit API/MCP tenant selection.
- **ADR:** [ADR-003 — tenant context and RBAC](../adr/ADR-003-tenant-context-and-rbac.md).

### AD-4 — Global authoritative reference data, private tenant sources `[ADOPTED]`

- **Binds:** USMO registry, catalogs, catalog candidates, tenant source library and evidence.
- **Prevents:** tenant administrators from silently changing data consumed by every tenant or one tenant reading another tenant's private source.
- **Rule:** tenant application roles read platform-owned USMO/catalog data; only a trusted operations import process may update global records; source/library records are shared only within their owning tenant; there is no global publication path.
- **Why:** ADR-004 records the approved global-reference and tenant-private-source policy.
- **ADR:** [ADR-004 — global reference data](../adr/ADR-004-global-reference-data.md).

### AD-5 — Membership-scoped role grants `[PROPOSED]`

- **Binds:** authorization dependencies, API/MCP adapters, tenant user administration and custom roles.
- **Prevents:** a global role or custom-role grant from leaking privileges between memberships.
- **Rule:** retain `CREATOR`, `SME_REVIEWER`, `ADMIN` and `VIEWER`; assign system/custom role grants on `TenantMembership`; tenant `ADMIN` operates only on that tenant; do not create a tenant-facing global administrator. Operations import access is separate and cannot read tenant business data.
- **Why:** it preserves existing capability semantics while narrowing them to the selected tenant.
- **ADR:** [ADR-003 — tenant context and RBAC](../adr/ADR-003-tenant-context-and-rbac.md).

### AD-6 — LangGraph in the backend; Bedrock for inference; no AgentCore `[ADOPTED]`

- **Binds:** all agent-backed capabilities and local Docker Compose operation.
- **Prevents:** a second, separately authorized runtime from bypassing the API's tenant and approval controls.
- **Rule:** run a LangGraph supervisor and specialists in the backend worker; persist graph checkpoints in PostgreSQL; invoke Amazon Bedrock through a configurable integration; do not use AgentCore Runtime, Memory or Gateway.
- **Why:** the user explicitly removed the original AgentCore requirement and selected backend/worker execution.
- **ADR:** [ADR-005 — LangGraph and Bedrock](../adr/ADR-005-langgraph-and-bedrock.md).

### AD-7 — Human approval before agent business writes `[ADOPTED]`

- **Binds:** all agent-initiated domain mutations, including generated rows, concepts, alignments and destructive operations.
- **Prevents:** prompt injection, model error or a tool call from changing domain state without an accountable person.
- **Rule:** agents return proposals only; a separately authenticated and authorized human approves the exact tenant/resource/revision-bound proposal; deterministic services revalidate before commit. AI cannot approve or publish.
- **Why:** this is an explicit platform requirement; internal checkpoint/job/audit writes remain deterministic system operations.
- **ADR:** [ADR-006 — human approval](../adr/ADR-006-human-approval.md).

### AD-8 — PostgreSQL owns workflow and agent state `[PROPOSED]`

- **Binds:** durable job claims, LangGraph checkpoint/resume and domain persistence.
- **Prevents:** process-local or container-local agent state from being lost or resumed without tenant checks.
- **Rule:** store domain entities, durable job state and graph checkpoints in PostgreSQL; use S3/object storage only for binary source/export assets; validate tenant context at checkpoint load and resume.
- **Why:** it meets the requested PostgreSQL checkpointer contract and preserves transactional consistency.
- **ADR:** [ADR-005 — LangGraph and Bedrock](../adr/ADR-005-langgraph-and-bedrock.md).

### AD-9 — Single-instance operational envelope `[ADOPTED]`

- **Binds:** local and initial deployed topology.
- **Prevents:** unrequested HA/DR, multi-region, replica, failover or backup automation scope.
- **Rule:** keep deployment containerized and single-instance capable; do not design multi-region or automated recovery. Local Compose runs frontend, API/worker and PostgreSQL; the worker reuses the backend image.
- **Why:** the user explicitly excluded HA and DR.
- **ADR:** [ADR-007 — single-instance envelope](../adr/ADR-007-single-instance-envelope.md).

### AD-10 — Fixed target stack and national contract `[ADOPTED]`

- **Binds:** all implementation capabilities.
- **Prevents:** stack drift and incompatible national exports.
- **Rule:** use Next.js App Router/TypeScript in `frontend/`; Python/FastAPI, LangChain/LangGraph, SQLAlchemy 2.x and Alembic in `backend/`; PostgreSQL; Amazon Bedrock; Dockerfiles for frontend/backend and root Compose. Preserve the 14-column national schema. Do not add AgentCore.
- **Why:** these are user-selected stack constraints; AgentCore was explicitly removed later in Phase 2.
- **ADR:** [ADR-008 — target stack and contract](../adr/ADR-008-target-stack-and-contract.md).

No numeric performance, quality or spend target beyond the PRD's 600-second genesis budget was supplied. ADs preserve the binary invariants above; quantitative pass/fail gates remain deferred rather than fabricated.

## Consistency conventions

| Concern | Convention |
|---|---|
| IDs | UUID primary keys for application records; registry/catalog IDs are imported authoritative values and never model-generated |
| Tenant scope | Tenant-owned row has required `tenant_id`; relations use tenant-aware foreign keys; global reference rows are explicitly platform-owned |
| Roles | The four existing system roles retain their capability meaning; role and custom grants resolve through the active tenant membership; custom roles remain subsets of Creator, SME Reviewer or Viewer, never Admin |
| Time | Persist UTC timestamps with timezone; serialize ISO-8601 UTC |
| State changes | Route mutations through domain services; use optimistic revisions and explicit state transitions |
| AI output | Treat model output and source text as untrusted; validate typed proposals and candidate IDs deterministically |
| Approval | Persist human actor, tenant, proposal hash, resource and expected revision; invalidate approval when any bound value changes |
| Errors | Use explicit typed errors and API error envelopes; never hide persistence, provider or validation failure behind defaults |
| Logging | Structured request/task IDs; redact tokens, secrets, passwords and unnecessary PII; include tenant ID only in access-controlled operational telemetry |
| Configuration | Load backend configuration with `pydantic-settings`; local AWS credentials only from ignored `backend/.env`; production credentials via workload IAM role |
| Secrets files | Root and backend ignore `.env`; commit `backend/.env.example` with variable names and placeholders only |
| Authentication | Use signed JWTs tied to revocable server-side sessions; hash local passwords with a secure password-hashing algorithm; keep the production IdP choice open until roster discovery |
| Dependencies | Lock compatible versions at implementation start; do not pin unverified model IDs or SDK versions in this architecture |

## Stack

| Name | Target | Version policy |
|---|---|---|
| Frontend | React, Next.js App Router, TypeScript | Select and lock at Phase 3; no version pin in Phase 2 |
| API | Python, FastAPI | Select supported Python/FastAPI versions at Phase 3 |
| ORM/migrations | SQLAlchemy 2.x, Alembic | SQLAlchemy major line is fixed; pin compatible versions at Phase 3 |
| Database | PostgreSQL | Pin the supported major version before migrations |
| Agent orchestration | LangChain and LangGraph | Select mutually compatible versions and PostgreSQL checkpointer at Phase 3 |
| Inference | Amazon Bedrock, configurable per-agent model ID | Bedrock only; model ID, region and output-token cap are deployment configuration |
| Object storage | S3 for uploaded files and exports | Tenant-scoped object keys and short-lived presigned URLs |
| Packaging | Dockerfiles for frontend and backend; root Docker Compose | Compose is local development/test; API and worker reuse backend image |
| Quality tooling | Ruff and mypy; ESLint and Prettier | Configure and gate in the corresponding backend/frontend setup |

No exact dependency versions or model IDs were web-pinned in this Phase 2 draft. Version selection is deferred to the dependency/compatibility validation in Phase 3; no model is selected without account-region access, quality and cost evaluation.

## Structural seed and operations

### Repository seed

```text
frontend/                 Next.js App Router UI
  Dockerfile
  README.md
backend/
  Dockerfile              shared image for API and worker
  README.md
  .env                    local only; ignored
  .env.example            names/placeholders only
  app/
    api/                  routers, auth dependencies, request schemas
    core/                 settings, security, tenancy, error handling
    db/                   SQLAlchemy models, sessions, Alembic migrations
    agents/               LangGraph graphs, typed state, tools, prompts
    services/             domain services and authorization-aware operations
    workers/              durable job runner
  tests/                  unit, API, tenant-isolation and graph-tool tests
docs/
  architecture/           approved architecture spine
  adr/                    architecture decision records
  feature-parity.md       approved feature parity matrix
  runbook.md              local and deployed operations
  Spine-Platform-PRD.md
  CHANGELOG.md
README.md                 project entrypoint and local startup
.gitignore                ignores secrets, local databases and read-only reference code
docker-compose.yml        frontend, API, worker, PostgreSQL
```

### Core entity relationships

```mermaid
erDiagram
    USER ||--o{ TENANT_MEMBERSHIP : joins
    TENANT ||--o{ TENANT_MEMBERSHIP : contains
    TENANT ||--o{ SPINE : owns
    SPINE ||--o{ SPINE_VERSION : versions
    SPINE_VERSION ||--o{ SPINE_ROW : contains
    SPINE ||--o{ SOURCE : owns
    SOURCE ||--o{ EVIDENCE : supports
    SPINE_VERSION ||--o{ REVIEW : reviewed_by
    REVIEW ||--o| REVIEW_APPROVAL : records
    USER ||--o{ REVIEW_APPROVAL : decides
    ACTION_PROPOSAL ||--o| ACTION_APPROVAL : commits
    USER ||--o{ ACTION_APPROVAL : authorizes
    TENANT ||--o{ GENERATION_JOB : scopes
    TENANT ||--o{ AGENT_CHECKPOINT : scopes
    SPINE_VERSION ||--o{ VERSION_CONCEPT : proposes
    VERSION_CONCEPT }o--o{ ALIGNMENT : maps
    ALIGNMENT }o--|| CATALOG_ITEM : selects
    ALIGNMENT }o--o| USMO_ENTRY : selects
    CATALOG ||--o{ CATALOG_VERSION : versions
    CATALOG_VERSION ||--o{ CATALOG_ITEM : contains
    USMO_ENTRY ||--o{ USMO_REVISION : revises
```

The ERD names ownership only. It does not define columns, indexes, exact checkpointer tables, data retention, or migration order.

### Deployment and operation

- Local `docker-compose.yml` runs the Next.js frontend, FastAPI API, a backend-image worker, and PostgreSQL with health checks. The worker is a separate process so HTTP requests do not own long-running generation jobs.
- Keep the API and worker on the same backend image and domain services. A PostgreSQL durable job claim provides the initial queue; no external queue is required by this architecture.
- The deployed topology and AWS region remain open. The first deployment may be a single instance. Use Bedrock IAM permissions scoped to the required inference actions and approved model resources; do not put static credentials in images, frontend config or logs.
- Keep upload and export objects in S3 under tenant-prefixed paths; issue short-lived URLs only after tenant and capability checks.
- Expose health/readiness endpoints for frontend, API, worker and PostgreSQL; readiness checks include required database connectivity without returning secrets.
- Instrument API latency, job duration/outcome, graph step/tool counts, input/output tokens, Bedrock errors, tenant authorization denials and export failures. Redact prompts and source contents by default; permit sampled evaluation traces only under explicit retention/access controls.
- Require tests for missing tenant context, mismatched host/header, cross-tenant API reads/writes, cross-tenant relation IDs, checkpoint resume, tool-call tenant substitution, unauthenticated/unauthorized routes, pending-proposal approval, stale revisions, approval/publish separation and the national export schema.
- Validate request data with typed schemas, use SQLAlchemy parameterized queries, restrict CORS to configured origins, and rate-limit authentication endpoints. Apply public-address checks before every user-supplied URL fetch and after each redirect; do not let a URL reach a crawler before validation.
- Gate backend tests, tenant-isolation tests, Ruff and mypy in backend CI; gate frontend tests, ESLint, Prettier and type checks in frontend CI.
- Before the production agent gate, define numerical generation latency, concurrency, cost, loop/tool-call, retention and evaluation thresholds. The existing 600-second K12 genesis budget remains the only numeric product performance bound presently evidenced.
- Disaster recovery, high availability, replicas, failover, multi-region deployment and backup automation are explicitly out of scope.

## Contract index

| Contract | Status | Owning capability | Canonical path |
|---|---|---|---|
| National 14-column export | Existing contract; preserve | Export | `backend/app/services/export/` (Phase 3/4 target) |
| Tenant resolution and authorization context | Proposed in this spine | Identity/tenancy | `backend/app/core/tenancy.py` and auth dependencies |
| Tenant-aware database/RLS policy | Proposed in this spine | Persistence/tenancy | `backend/app/db/` migrations |
| LangGraph state and tenant-safe checkpoint adapter | Proposed; checkpointer compatibility deferred | Agent runtime | `backend/app/agents/state.py` and `backend/app/db/` |
| Human-approved action proposal | Required by invariant; schema deferred | Review/agent service | `backend/app/services/approval/` |
| REST and MCP service authorization | Existing behavior to preserve, tenant contract new | API/external access | `backend/app/api/` |
| CRE export profile/template and reproducibility | Existing contract to preserve | Export | `backend/app/services/export/cre/` |

These are target paths, not files created in Phase 2. The feature-owning implementation phase must define and test each concrete schema and API contract before another capability consumes it.

## Capability map

| Capability | Module/service location | Governing decisions |
|---|---|---|
| `CAP-1` Identity, RBAC and tenant membership | `frontend/app/login`, `backend/app/core/`, `backend/app/api/auth/`, `backend/app/services/identity/` | AD-2, AD-3, AD-5 |
| `CAP-2` Spine creation, versioning and editor | `frontend/app/spines/`, `backend/app/services/spine/` | AD-1, AD-2, AD-10 |
| `CAP-3` Sources, evidence and crawling | `frontend/app/library/`, `backend/app/services/sources/` | AD-2, AD-4, AD-7 |
| `CAP-4` Generation and enrichment | `frontend/app/spines/`, `backend/app/agents/`, `backend/app/workers/` | AD-2, AD-6, AD-7, AD-8 |
| `CAP-5` SME review, approval and publication | `frontend/app/reviews/`, `backend/app/services/review/` | AD-2, AD-5, AD-7 |
| `CAP-6` USMO registry and tenant concepts | `frontend/app/admin/usmo-registry/`, `backend/app/services/usmo/` | AD-2, AD-4, AD-6, AD-7 |
| `CAP-7` Catalogs and alignments | `frontend/app/admin/catalogs/`, `backend/app/services/catalog/` | AD-2, AD-4, AD-6, AD-7 |
| `CAP-8` Standards crosswalk P8 | `backend/app/agents/`, `backend/app/services/crosswalk/` | AD-4, AD-6, AD-7; activation deferred |
| `CAP-9` National/CRE export | `frontend/app/spines/`, `backend/app/services/export/` | AD-2, AD-4, AD-10 |
| `CAP-10` MCP external client | `backend/app/api/mcp/` and shared domain services | AD-2, AD-3, AD-5, AD-7 |
| `CAP-11` Audit, AI usage and observability | `backend/app/services/audit/`, `backend/app/services/ai_usage/` | AD-1, AD-2, AD-6, AD-8 |
| `CAP-12` Legacy backfill (P9) | `backend/app/services/backfill/` (operator script; no admin UI) | AD-2, AD-5, AD-7; scope defined in `docs/phase-1-decisions.md` |

The capability map preserves the reference's module groups. P8 remains disabled until the product owner confirms parity scope; no capability may be silently dropped from the approved parity matrix.

## Explicitly deferred decisions

| Decision | Owner | Revisit trigger |
|---|---|---|
| Concrete tenant table columns, composite constraints, RLS SQL, transaction hooks and connection-pool tests | Backend/data engineering | Before Phase 3 migration is approved |
| Whether the installed LangGraph PostgreSQL saver supports the required tenant-keyed checkpoint policy or needs an adapter | Backend/agent engineering | Before graph persistence implementation |
| Production identity provider, user/Cognito export and password reset/migration flow | Product owner and identity administrator | Before Phase 3 auth implementation |
| Mapping legacy `organization_id` and user roles to tenant memberships | Data owner and product owner | Before the first data migration |
| Global USMO/catalog import format, source-of-truth, licensing and operating cadence | Assessment/data owner | Before reference data is loaded |
| P8 standards-crosswalk activation and any remaining optional provider parity | Product owner | Before Phase 4 crosswalk work |
| Agent invocation turn/tool limits, per-tenant spend cap and evaluation pass thresholds | Product owner, SMEs and operations | Before enabling production agent jobs |
| API latency/concurrency target, retention periods, deployed region and single-instance hosting target | Product owner and operations | Before Phase 6 deployment |
| Whether approval of a proposal may be delegated and exact re-approval UX for stale proposals | Product owner and review SMEs | Before Phase 4 write-tool implementation |
| External MCP tenant selection and token/client registration policy | Product owner and security owner | Before Phase 4 MCP implementation |

Phase 2 defines no table-level schema, endpoint payloads, deployable infrastructure or concrete Bedrock model IDs. Those decisions belong to the feature implementation and deployment phases above.

## Open questions

- **Product owner:** approve the proposed shared-schema PostgreSQL RLS model and tenant-scoped system roles before Phase 3.
- **Product owner:** confirm that tenant `ADMIN` manages only its tenant and trusted operations imports are the only writers of global USMO/catalog data.
- **Identity administrator:** identify the authorized production user/Cognito source of truth; Phase 1 did not inspect live accounts.
- **Data owner:** resolve the legacy `organization_id` schema mismatch before migration design.
- **Product owner and operations:** supply numeric throughput, latency, cost, retention and evaluation bounds; only the PRD's 600-second genesis budget is currently measurable.
- **Product owner:** confirm P8 crosswalk remains deferred and disabled until its candidate-data source and acceptance criteria are approved.
- **Review SMEs:** confirm that human approval applies to every agent-initiated business-data mutation, including draft generation, while backend-owned job/checkpoint/audit persistence remains automatic.
- **Security owner:** confirm the deployment IdP, trusted host/proxy list and MCP client registration model before external access is enabled.
- **Checkpoint 2:** review the architecture and each companion ADR; no application code is authorized by this document alone.
