# Transformation decisions and parity differences

Phases A and B were reviewed, and Phase C was authorized by the user. Phase D and
later remain gated on preceding phase reports and explicit user go-ahead.
The reference tree is read-only. Existing root backend/frontend code and existing
untracked parity work are not inputs to the target implementation.

## Confirmed decisions

| Topic | Decision | Effect |
|---|---|---|
| Tracing | Self-host LangSmith | No SaaS trace export. Hosting requirements and redaction controls remain to be implemented in Phase F. |
| Models | Bedrock, with optional Ollama for the admin input generator only | Preserve ADR-009 restrictions; reference OpenAI provider is intentionally replaced. |
| Pilot agents | Build LangGraph during the pilot | Phase F is in pilot scope; overrides PRD section 10's exclusion of a new autonomous stack. Human approval remains mandatory. |
| Identity | One Cognito user pool with tenant claims | Overrides local session/password authentication as the target login mechanism. PostgreSQL membership remains authoritative for tenant access and roles. |
| Availability | Single-AZ application and RDS; no HA or DR | One API task and one separate worker task; no replicas, failover or DR. An RDS subnet group spanning two AZs does not imply a Multi-AZ DB. No resources created. |
| Crawler | Integrate into the shared backend container image, execute in the worker process | Replaces the prompt's crawler Lambda path in Phase E. API requests enqueue work; validated URLs and redirect checks remain required. |
| Generation Lambda | Retire after ECS worker parity passes | No Lambda fallback in the completed target; retirement is a later cutover gate, not an action in Phase A. |
| P8 crosswalk | Ship disabled | Baseline records the reference routes without enabling crosswalk in the target. Enabling requires an explicit later decision. |
| Jobs | PostgreSQL durable job queue | Explicit follow-up decision supersedes SQS/retry queue/DLQ requirements in the prompt. Preserve durable retries and terminal failure visibility in PostgreSQL. No SQS infrastructure. |
| Code location | All new code under `spine-platform/` | Existing root applications remain untouched. |
| External actions | No commit, push, deploy or AWS resource creation | Each requires a separate user request/approval. |

## Baseline scope and differences

- Phase A calls the real reference national CSV/XLSX builders and CRE workbook
  builder using synthetic, fixed fixtures. It does not exercise database-backed
  readiness/eligibility, row resolution, S3 persistence, or endpoint execution.
  Those must be tested with the data model, authorization and application phases.
- XLSX ZIP timestamps and document metadata can vary. Store original workbooks
  and compare cell values, cell types, number formats, sheet order/visibility,
  merged ranges, freeze panes and conditional-format rule types/ranges. Compare
  CSV bytes exactly and CRE canonical content hashes. Other styling and metadata
  are outside this baseline's equivalence definition.
- The CRE reference template retains 5,287 formatted rows even for a three-row
  fixture. This is preserved, not treated as 5,286 exported records. The snapshot
  stores populated rows plus full dimensions and a digest of every cell's value,
  type and number format, including empty formatted template rows.
- Capture HTTP routes, dependency names, OpenAPI request/response schemas and
  role/capability catalogues. Execute the reference capability resolver for active,
  inactive, anonymous and unknown-role actors, plus custom-role grant filtering.
  This is not proof of ownership, assigned-review, or resource-specific RBAC.
- `reference_auth_exceptions.json` inventories routes without `get_current_user`.
  These are reference facts, not authorization exceptions approved for the target.
  Phase D must classify public authentication/operational endpoints explicitly
  and enforce deny-by-default everywhere else. Dependency presence alone is not
  proof that authorization is effective.
- MCP mounting is disabled for the HTTP baseline. Its 12-tool contract, OAuth and
  tenant/approval controls are Phase G work; they are not silently counted as
  covered HTTP routes.
- Phase A did not implement a target application. Passing its baseline tests
  proves repeatability of the reference baseline, not target/reference parity.
  Future implementations must run against these fixed goldens using a target
  adapter; ordinary tests must never refresh the goldens.

## Phase gates

| Phase | Status / reason open |
|---|---|
| A | Baseline harness implemented; validation results recorded in PHASE-A-REPORT.md. |
| B | Complete with user-approved reduced validation; API/idle worker, static frontend, Compose and network skeleton implemented. Results and runtime/validator limitations recorded in PHASE-B-REPORT.md. |
| C | Complete: 47-table reference baseline, tenant backfill/composite FKs, forced RLS, memberships and governed records; real PostgreSQL tests passed. See PHASE-C-REPORT.md. |
| D | Awaiting user go-ahead after C; Cognito integration and authorized roster migration plan pending. |
| E | Awaiting D; API/worker split, PostgreSQL queue, crawler integration and generation parity pending. |
| F | Awaiting E; pilot LangGraph agents, human approvals and self-hosted tracing pending. |
| G | Awaiting F; MCP tool and tenant/approval integration pending. |
| H | Awaiting G; frontend authentication and flow parity pending. |
| I | Awaiting H; full security scan, invariant verification and cutover/rollback plan pending. |

## Invariant evidence ledger

| Invariant | Phase A evidence / remaining gate |
|---|---|
| INV-1 | C real PostgreSQL tests verify unfiltered reads, cross-tenant writes/FKs, missing/malformed context, owner FORCE RLS and pooled transaction reset. UI/API/MCP integration remains D/E/G. |
| INV-2 | National 14-column and CRE 233-column builder output tests, including empty national export. Database-backed export eligibility/resolution remains pending. |
| INV-3 | C separates the human approval writer from API/worker roles, binds approvals to exact proposals/actors, and denies runtime approval/status writes. Actual Cognito human proof, capabilities and candidate-only tools remain D/F. |
| INV-4 | C tests approved/PUBLISHED version and materialized-content immutability, parent locking against concurrent approval, append-only history, and retention of an approved CRE mapping when a new draft is created. Regeneration copy-forward and source lifecycle remain E/F. |
| INV-5 | B tests target route default-deny and explicit liveness exception, SG default-egress suppression, scoped ingress, and negative unsafe-network mutations. Full business route/RBAC and deployment checks remain D/E/G/I. |
| INV-6 | C worker role cannot commit business rows and may write only proposals and named system-state tables. Exact approval persistence is guarded. Complete approval-before-agent execution, freshness/idempotency and MCP writes remain F/G. |
| INV-7 | Oracle strips inherited credentials and rejects dotenv reads/network access. Full repository/image/config secret scan remains Phase I; no clean-repository claim made. |
| INV-8 | B network policy tests exactly one NAT/VPN association, primary-AZ endpoints and no autoscaling/replicas/SQS/Lambda resources. ALB/RDS require secondary subnets only; real ECS/RDS placement checks remain future provisioning gates. |
| INV-9 | Reference role catalogues, capability matrices and custom-role filtering captured and tested. Resource/ownership semantics and target parity pending D/E. |

## Open implementation questions

- Authorized user roster, identity mapping and password reset/onboarding require
  an authorized export without password hashes before identity migration.
- AWS region, resource naming and production sizing are not selected; no deploy
  is authorized. Self-hosted LangSmith prerequisites and compatibility require
  validation before F. Any conflict with the single-instance/no-HA envelope must
  be presented to the user before implementation.
- Queue retry policy, job idempotency, stale-claim recovery and terminal failures
  need concrete contracts in E; PostgreSQL replaces SQS semantics, not reliability.
- B validation: user explicitly skipped installation of missing cfn-lint/cfn-guard.
  Only project structural/security tests ran; AWS schema, Guard and account-aware
  checks remain unperformed. Docker daemon is unavailable; image/runtime checks
  must pass before deployment. These are reported gaps, not passing checks.
- Network reserves two-AZ ALB and RDS subnet-group prerequisites while app/DB
  placement stays single-AZ. The VPN uses existing ACM mutual-TLS certificate
  references for operators; certificate access never grants tenant authority.
- API egress for Cognito JWKS must be explicitly designed in D/E. B permits no
  general API public egress. Worker public TCP 443 is reserved for validated
  crawling; DNS/IP/redirect checks are application requirements in E. Phase E must
  compare reference HTTP-only/redirect behavior before deciding whether a bounded
  public TCP 80 exception is needed; HTTPS-only parity is not assumed.
- Local Compose uses PostgreSQL 17, with an initialization-only owner and a runtime
  secret file. C implements/tests the non-owner group roles, tenant context and
  schema migrations. API/worker business integration and real login-secret
  provisioning remain later-phase work; they never receive the local owner secret.
- C tested real PostgreSQL 19.0 in disposable loopback clusters. PostgreSQL 17/RDS
  and Docker execution are not certified by those tests. No existing DB was migrated.
- C baseline derives from 47 reference ORM tables, not a production schema or full
  original Alembic chain. Schema/type/organization drift aborts migration; any
  existing-data adoption/stamping needs a reviewed export and schema mapping.
- C preserves legacy object keys; E/I must plan tenant-prefix object migration and
  presigned-access checks before cutover. No S3 objects were read, moved or written.
- C freezes approved version status/metadata too. Publication must append separate
  human records instead of mutating a frozen version. Pinned source/evidence
  mutation lifecycle and regeneration copy-forward remain explicit E/F gates.
- C retains the legacy global user role only for backfill; runtime column grants
  exclude it and password hashes. Membership role is the authority. D must implement
  the verified-subject identity lookup and onboarding interface without broadening
  tenant access or granting runtime schema-owner credentials.

## Phase D implementation decisions

Phase D implementation decisions (source architecture/ADRs remain unchanged):

- Require Cognito access tokens, a fixed public client and API scope, signed
  tenant allowlist, and active PostgreSQL membership. No ID-token substitution,
  claim-role authorization, email linking or development/password bridge.
- Resolve verified subjects within candidate tenant RLS using the API login;
  preserve the restricted user-column grants. No broad identity-reader role.
- Bundle the reference capability catalogue; apply live tenant custom-role
  narrowing and reusable ownership/review policies before Phase E route porting.
- Add migration `0003_identity` for opaque subject storage and private global
  refresh-family revocations. Narrow API-only SQL functions retain tenant checks
  and validate the actor for logout. Other runtime roles have no store access.
- Supply a dry-run-first, migrator-only binding tool for existing users and a
  password-free onboarding plan. No real user data or AWS identity was touched.
- Keep Phase B's API egress closed. Document exact regional JWKS destination and
  a destination-filtered deployment path; network/proxy provisioning and live
  identity tests remain mandatory before deployment. No new public-egress rule.
- Legacy login/change-password routes are intentionally absent; Cognito code/PKCE
  browser login and hosted logout belong to H. API logout requires authentication
  and locally revokes one refresh family across tenants, not every user session.

## Proposed document changes (not applied)

1. Architecture: replace deferred identity/hosting choices with Cognito, the
   specified AWS topology and the confirmed single-AZ envelope.
2. Architecture/ADR-005: document self-hosted LangSmith and pilot agent scope.
3. Architecture: document integrated worker crawler and generation Lambda retirement.
4. Prompt infrastructure/worker phase wording: replace SQS with PostgreSQL job claims.
5. PRD section 10: reflect the explicit pilot LangGraph exception.

Architecture and ADR files are not edited by this transformation.

## Phase E slice 1 — queue, worker and crawler guard

Decisions confirmed by the user:
- PostgreSQL durable queue (`job_queue`, migration `0004_job_queue`), no SQS.
- Retries: 5 attempts, exponential backoff 30s doubling, capped at 900s. Leases last 600s.
  A stale claim on its final attempt becomes FAILED and is not reclaimed.
- Crawler: HTTPS only on port 443. Plain HTTP is refused, so the worker needs no TCP 80 rule.

Deviations and design choices to review:
- The claim function `claim_next_job` is SECURITY DEFINER, owned by the schema owner, with a
  pinned search_path. It is the only path by which a worker sees jobs across tenants, and it is
  granted to `spine_worker` alone. Completion and failure run in tenant-scoped sessions.
- Queue records keep only exception class names in `last_error`, so URLs and secrets never
  reach the table or logs.
- Crawler fetches pin each hop to a validated IP and send the original host as Host and SNI.
  Redirects are followed manually, up to 5 hops, and each hop is validated again. Responses are
  capped at 5 MiB.
- Reference behaviour differs: the reference crawler also accepts plain HTTP and the Lambda path.
  This slice does not port the reference fetch or extraction logic; it provides only the
  validated fetch primitive and a generic handler that records status, size and redirect count.

Open items for later slices:
- Live TLS verification of the SNI-pinned connection has not been tested against a real
  HTTPS endpoint. Only MockTransport was used.
- DNS rebinding between validation and connection is mitigated by pinning, not eliminated, and
  needs a live-network test.
- Generation jobs, the CRAWL_SOURCE persistence path into source evidence, and
  tenant-prefixed object storage are not implemented.
- The worker's SPINE_WORKER_DB_SECRET_ARN and SPINE_DB_CA_FILE configuration needs a deployment
  definition and was not run against RDS.

## Phase E slice 2 — national CSV export route

Ported: `GET /api/v1/spines/{spine_id}/export?format=csv` for the current version's 14 national
columns, using the reference read rules (ADMIN; VIEWER only PUBLISHED; CREATOR owner;
SME_REVIEWER non-draft and assigned or reviewed; other roles denied). Cross-tenant spines return
404 under forced RLS.

Deviations from the reference, to review:
- XLSX is refused with 409 `EXPORT_NOT_PORTED`. The reference workbook also needs the mechanical
  Self_Check sheet, which is not ported.
- K-12 rows and non-`legacy-v1` output profiles are refused with 409 `EXPORT_NOT_PORTED`.
  The reference's K-12 expansion and reconciliation are not ported.
- The reference's best-effort S3 persistence and presigned URL are not ported. The response is
  returned inline only.
- The CRE/USMO workbook export is not ported.
- Eligibility, read rules and row ordering were ported by reading the reference code. The
  test data is synthetic. The reference's own DB-backed tests were not run against the target.

Verification: the CSV matches the Phase A goldens byte for byte. Full target suite: 211 passed,
no skips. Lint and format clean.

## Local development login and frontend shell (Phase D/H interim)

Decision: Cognito is not running for local development. The target uses a local password login
backed by PostgreSQL, enabled only when `SPINE_ENV=local` and `SPINE_LOCAL_AUTH_SECRET` is at least
32 characters. This was approved by the user. Cognito remains the design for deployed use (Phase D).

Deviations from the Cognito design and the ADRs, to review:
- **Signing:** local tokens are HS256 with `SPINE_LOCAL_AUTH_SECRET`, not Cognito RS256. Issuer
  `spine-local`, client `spine-local-web`, scope `spine-api/access`, lifetime 3600 s, no refresh
  token. The same `VerifiedIdentity` and tenant-membership checks are used.
- **Subject:** `users.cognito_sub` holds the user's UUID string for local users. The
  `local:<uuid>` form was rejected because the column is `VARCHAR(36)`.
- **No foreign key** from `local_credentials.user_id` to `users`. Under forced RLS the owner's
  foreign-key check fails, so the lookup function joins the tables instead.
- **Lookup function:** `local_login_memberships` is SECURITY DEFINER, owned by the schema owner,
  and executable only by `spine_api`. Migration 0005 first used `row_security = off`, which makes
  PostgreSQL raise an error on forced-RLS tables. That setting was removed.
- **Migration 0006** gives the owner SELECT on `tenants` and `tenant_memberships` only while the
  transaction-local flag `app.local_login` is `on`. Only the lookup function sets the flag. The
  API role is not the owner and cannot use it. This is a new access path that Cognito mode does
  not need, and it needs review.
- **Migration 0005 and 0006 were rerun locally.** The local migration pointer was reset to 0005
  once, and 0006's SQL was made idempotent. Local development only; no published migration
  history was changed.
- **Auth lock fix:** `auth_lock` was a non-reentrant `Lock`, which deadlocked the first
  authenticated request. It is now an `RLock`. This affects Cognito mode as well.
- **No rate limiting or lockout** on local login. Passwords are scrypt hashes (n=2^14, r=8, p=1).
- **CORS** is added only in local mode, for `http://127.0.0.1:3000` and `http://localhost:3000`.
- **Seed accounts** are created by `backend/scripts/seed_local_users.py` in tenant `academian`:
  one ADMIN (`BOOTSTRAP_ADMIN_EMAIL`) and CREATOR, SME_REVIEWER and VIEWER test users at
  `@local.invalid`. Passwords follow the pattern `academian` plus three digits. They are stored
  in the gitignored `backend/.localdb/seed-passwords.txt`, not in the repo or this log. These
  are weak test passwords and must not be used outside local development.
- **Local database:** a PostgreSQL 19 cluster in `backend/.localdb/` (gitignored) on
  127.0.0.1:5433. Its superuser and role passwords are in `.localdb/secrets.json`. The API role
  is `spine_local_api`, and its URL is in `backend/.env` as `SPINE_LOCAL_DATABASE_URL`.
- **`.env` has no loader.** Variables must be exported before starting uvicorn.
- **`BOOTSTRAP_ADMIN_PASSWORD` was renamed** to `BOOTSTRAP_ADMIN_PASSWORD_OLD` in `backend/.env`,
  as the user asked. The value is unchanged and unused.

Frontend shell (Phase H, interim):
- Ported from the reference: layout, global styles, error and not-found pages, header,
  `RequireAuth`, UI helpers, types, and permission rules.
- Login is email and password, followed by a tenant picker when the account has several tenants.
  The token is held in memory until a tenant is chosen. Session storage keeps the tenant id,
  tenant name, token and expiry.
- API client: `Authorization: Bearer` and `X-Tenant-Id` (UUID). The reference used
  `X-Tenant-Slug` and `/auth/login`, which are replaced.
- `/me` returns `user_id`, `email`, `name`, `role` and `is_active`. The reference also returned
  `tenant_id` and `tenant_slug`, which the target `/me` does not yet return. The tenant name comes
  from the login response.
- Pages `/`, `/library`, `/reviews` and `/spines/new` show "Not yet available" notices. Their
  backend routes are not ported. The reference pages that called them were not copied.
- Dynamic routes `/spines/[spineId]` and `/reviews/[spineId]/[versionId]` are not ported. Static
  export needs `generateStaticParams` for them, and they need unported endpoints.
- The reference Vitest tests (`api`, `session`, `contract`, `directory`, `permissions`,
  `LoginForm`, `ui`) are not ported. They need the reference's extra dev dependencies. The target
  test script is still `node --test` with only the static-hosting check.
- `tsconfig.json` gained the `@/*` path alias used by the reference code.
- `next.config.ts` disables `agentRules` and `agentUpgrade`, so `next dev` does not write
  `AGENTS.md` or rewrite `next-env.d.ts`.

Verification (local, not CI):
- Backend suite: 233 passed, before the last lint-only edits. After them: local-auth and
  token tests pass (71).
- Ruff clean on `src`, `tests`, `alembic`, `scripts`.
- Frontend: typecheck, lint, Prettier, static build and the static-hosting test pass.
- Live check: login page renders; CORS preflight from `127.0.0.1:3000` is allowed; a live
  sign-in as creator returns 200; `/me` with a bearer token and tenant header returns 200; a
  wrong password returns 401; a tampered token returns 401.
- DB-backed login tests (`backend/tests/test_local_login_db.py`, 13 tests, real PostgreSQL 19 on
  a disposable cluster) cover: single and multi-tenant login, case-insensitive email, wrong
  password, unknown and disabled users (one identical 401), inactive memberships, token rejection
  for a tenant the user is not in, and API-role least privilege (no direct read of
  `local_credentials`; no tenant rows without context; the login flag does not grant the API role
  access).
- A user whose only membership is inactive gets the same 401 as an unknown user, not an empty
  tenant list. This avoids revealing which accounts exist.
- Local token host binding: the token is accepted only when the request Host equals
  `SPINE_LOCAL_API_HOST` (default `127.0.0.1:8000`). Tests set it to `testserver`.
- Not verified: a browser click-through of the login and tenant-picker flow.

## Phase E slice 3 — spines core routes

Ported: `POST /api/v1/spines`, `GET /api/v1/spines`, `GET /api/v1/spines/{id}`,
`GET /api/v1/spines/{id}/versions`, `GET /api/v1/spines/{id}/versions/{vid}/rows`. Rules follow
the reference `services/spine/authoring.py`: ADMIN and CREATOR create; CREATOR, ADMIN and
SME_REVIEWER read drafts; VIEWER reads only spines with a PUBLISHED version. Queries run in a
`TenantSession`, so forced RLS applies.

Deviations, to review:
- Errors use the target envelope `{"error": {"code", "message"}}`. The reference returns FastAPI
  `detail` strings.
- Row `fields` expose the 14 national columns only. The reference exposes all 233 CRE columns,
  which are not in the target `spine_rows` as individual columns yet.
- Row `content_revision` is the version's `content_revision`. Target rows have no revision.
- The reference `title` is stored in `spines.name`.
- Create fills the NOT NULL catalogue columns with empty strings (`cluster`, `pathway` and their
  codes), and `output_profile` takes its database default `legacy-v1`. The reference create takes
  only a title; catalogue fields are set later.
- Not ported in this slice: state changes (submit, assign SME, request changes, approve,
  publish), row writes and clone, validation, audit, and the XLSX and CRE exports.
- Dependency note: `spines.read` and `spines.create` are the existing capability codes.

Verification: `backend/tests/test_spine_core_api.py`, 15 tests on real PostgreSQL covering the
role matrix, draft and published visibility, cross-tenant isolation through the API and a token
bound to another tenant, and the 14-column row mapping.

`tests/test_skeleton.py` asserted that `/api/v1/spines` returned 404. It now asserts 401, which
is the deny-by-default response for an unauthenticated caller of a ported route.

## Phase F slice 1 — proposal, approval and commit gate

Approved by the user: LangChain and LangGraph as dependencies. Pinned in `pyproject.toml` as
`langgraph==1.3.6` and `langchain-core==1.9.8`. Installed and importable in the local venv.
`requirements.lock` has NOT been regenerated, so it does not yet include them.

Built (`backend/src/spine_platform/agents/`):
- `governance.propose()`: an agent records an `ActionProposal` through the worker role. It
  writes nothing else.
- `governance.approve()`: records an `ActionApproval` through the human-approver role. The
  approval must match the stored change exactly. Database triggers enforce the hash binding and
  that the approver is the transaction actor.
- `governance.commit_approved()`: the only commit path. It takes a per-proposal advisory lock,
  then checks the approval exists, that the approval hash and change match the proposal, that
  the expected content revision still holds, and that the proposal has not already executed. It
  runs the caller's apply step and records a `PROPOSAL_EXECUTED` audit event in the same
  transaction. A failed apply rolls the record back.
- `agents/tools.py`: `ProposeTool` is bound to one tenant and one agent name. `AGENT_TOOLS` lists
  only `propose_change`. There is no approve, commit, publish or identifier-minting tool.

Verification: `backend/tests/test_agent_governance.py`, 12 tests on real PostgreSQL. They cover:
an agent proposal changes nothing; commit without approval is refused and applies nothing; the
worker role cannot insert an approval; a human approval of the exact change allows one commit; a
second commit is refused; a mismatched approval is refused; a stale revision blocks commit after
approval; a failed apply leaves no execution record; proposals and approvals are immutable; a
different tenant cannot approve or commit; unknown actions are refused; agents get only
`propose_change`.

Not built yet (Phase F, remaining):
- LangGraph supervisor and the five specialists (generation, source and evidence, USMO
  normalisation, catalogue alignment, review assistant). There are no model calls yet.
- The tenant-aware PostgreSQL checkpoint adapter for LangGraph.
- The execution step for each action type. `commit_approved()` takes an apply callback; no
  action type applies content yet.
- LangSmith tracing. ON HOLD, as instructed by the user.

Phase E remaining (not built): the other state-changing spine routes, row writes and clone,
validation, audit, library, crawl and evidence, generation in the worker, reviews and directory,
enrichment, USMO, crosswalk, catalogs, K-12, CRE export, approvals and MCP clients, and the
tenant-prefixed object-storage plan.

Verification of this round: full backend suite 273 passed; ruff check and format clean.

## Phase E slice 4 — spine state changes

Ported: `POST .../versions/{vid}/assign-sme`, `.../submit`, `.../request-changes`, `.../approve`,
`.../publish`. Rules follow the reference `services/spine/review.py`. The API role does assignment,
submission and change requests. Only the human-approver role does approval and publication, through
`SPINE_HUMAN_DATABASE_URL`. If that is unset, those two routes return 503 `HUMAN_ROLE_NOT_CONFIGURED`.

Database enforcement (migration 0007, `db/spine_transitions.sql`):
- A transition trigger allows non-human roles only DRAFT, GENERATED or CHANGES_REQUESTED to
  IN_REVIEW, and IN_REVIEW to CHANGES_REQUESTED. The human role may only move IN_REVIEW to
  APPROVED, APPROVED to PUBLISHED, and PUBLISHED to APPROVED (supersede). Anything else is refused.
- `protect_version()` is replaced. A human may change only status and approved/published timestamps
  on APPROVED or PUBLISHED versions, in those transitions. Content stays frozen; rows keep their own
  trigger.
- An assigned SME must be an active SME_REVIEWER in the same tenant.
- Column grants: the API role may update `spine_versions.status` and `spines.assigned_sme_id`,
  `spines.status`. The human role may update `spines.current_version_id` and insert
  `publication_records`.

Deviations, to review:
- Assigned SME lives on `spines.assigned_sme_id`. The reference stores it per version, and the
  target `spine_versions` table has no such column.
- Approval writes an immutable `approvals` row (decision APPROVED, notes). The reference records the
  approval on the version only.
- Publication inserts a `publication_records` row. The reference's superseded records cannot be
  marked SUPERSEDED because the target table is append-only. The prior record stays ACTIVE;
  `spines.current_version_id` identifies the current version.
- Submit and approve run the mechanical check on the 14 national columns only, not the reference's
  233 CRE fields. Its warnings match the reference rules otherwise.
- Conditional status UPDATEs: a concurrent change fails with 409 and does not overwrite.
- Not ported: row PATCH and POST, clone, validation endpoint, audit listing, and version creation.
  Version creation is needed before supersede can happen through the API; the supersede path was
  tested with a directly inserted prior publication.

Verification: `backend/tests/test_spine_transitions.py`, 12 tests on real PostgreSQL: assignment
rules, submit gating, SME-only change requests and approval, approval freezing content, the API role
being unable to reach APPROVED or PUBLISHED, the human role being unable to skip states, publish by
owner superseding the earlier version, publish requiring approval, cross-tenant 404, fail-closed
human engine, and audit events. The governance tests' `approve_version` helper now follows the legal
path (API submits, human approves), not a direct DRAFT to APPROVED jump.

## Phase F slice 2 — LangGraph supervisor

Built (`backend/src/spine_platform/agents/supervisor.py`): a `StateGraph` with a supervisor node
that routes one task to one of five specialists (generation, source_evidence, usmo_normalization,
catalogue_alignment, review_assistant). Each specialist proposes through its own tenant-bound
`ProposeTool` with the action fixed by `SPECIALIST_ACTIONS`, then ends. The graph has no approve,
commit, publish, apply or mint node.

Deviations and gaps, to review:
- No model calls. Specialists are deterministic and take the change from the task input. The
  Bedrock-backed generation will be added in a later step.
- No durable checkpointer. `langgraph-checkpoint-postgres` is not approved, so the graph compiles
  without a checkpointer and nothing persists between runs. This needs your approval before the
  tenant-aware PostgreSQL adapter (Phase F requirement) can be built.
- `langchain-core` is pinned but not yet imported by the graph.

Verification: `backend/tests/test_supervisor.py`, 10 tests: no forbidden nodes; missing tools refused
at build time; each specialist proposes only its own action (read as the owner, since forced RLS
hides the rows from a role with no tenant context); unknown task and missing change write nothing;
a graph proposal cannot commit without a human approval.

Status: full backend suite 295 passed. Ruff check and format clean.

## Phase E slice 5: spine authoring routes (rows, clone, validation, audit)

Routes added: `POST .../versions/{v}/rows`, `PATCH .../versions/{v}/rows/{row_id}`,
`POST .../versions/{v}/clone`, `GET .../versions/{v}/validation`, `GET .../versions/{v}/audit`.
Service: `backend/src/spine_platform/spines/authoring.py`. Tests: `backend/tests/test_spine_authoring_api.py` (12).

Deviations from the reference `authoring.py` and `review.py`:
- **Concurrency token:** the reference uses a per-row revision. The target uses
  `spine_versions.content_revision`, which increments on every row write. A stale token gets 409.
  Rows have no revision column. This is coarser: any write invalidates other editors' tokens for the version.
- **Duplicate Course_ID_National:** checked in the service. The database has no unique constraint on it.
- **Columns:** row writes accept the 14 national columns only. Reference accepts the 233-column CRE profile.
- **Clone:** `spine_versions` has no parent column, so the source version is recorded in
  `change_summary` text only. Clone copies the national and CRE-profile content columns, not enrichment state.
- **Audit listing:** returns `actor_id`, not the email. The reference joins to users. The join
  was dropped because the API role's RLS on `users` was not verified.
- **Validation:** the mechanical check covers the 14 national columns only (see slice 4).
- **Roles:** writes and clone are CREATOR (owned spines) and ADMIN. Viewer and SME are refused (403).
  Validation is CREATOR, SME_REVIEWER, ADMIN. Audit is CREATOR (owned) and ADMIN.
- **New capabilities:** `spines.validate` and `spines.audit_read` added to `auth/capabilities.json`.
- **Editable statuses:** DRAFT, GENERATED, CHANGES_REQUESTED. APPROVED and PUBLISHED return 409.
  The database trigger (migration 0002 and 0007) also freezes those rows.

## Local login: seed account for the project owner

`rkulkarni@academian.com` is seeded as ADMIN in the local tenant. Password is in the gitignored
`backend/.localdb/seed-passwords.txt`. Local development only. Not for any shared environment.

## Frontend: sign-in page theme

Centred card on a light background, with visible focus rings and a full-width primary button.
Styles are scoped under `.login-card` and `.login-form` in `frontend/app/globals.css`. Logic is unchanged.

## Phase E slice 6: source library and spine bindings

Decision (user, this session): use the reference code's library model, not the legacy crawl-revision model.

Migration `0008_library_sources`:
- Drops the legacy `library_sources`, `library_source_revisions` and `spine_library_bindings` tables.
  The migration refuses to run if any of them has rows. The local database had none.
- Creates `library_sources` (text or URL, immutable, forced RLS, tenant composite key) and
  `spine_source_bindings` (composite foreign keys to spines and library sources).
- Adds `uq_spines_tenant_id` on `spines (tenant_id, id)` if missing.
- Grants the API role SELECT and INSERT only. No UPDATE or DELETE, so library rows are immutable.

Routes: `POST /api/v1/library/text`, `POST /api/v1/library/url`, `GET /api/v1/library`,
`GET /api/v1/library/{id}`, `POST /api/v1/spines/{id}/sources`, `GET /api/v1/spines/{id}/sources`.
Service: `spines/library.py`. Text helpers: `sources/text.py`. Tests: `tests/test_spine_library_api.py` (9).

Deviations from the reference:
- **HTTPS only** for URL sources. The reference also allowed plain HTTP. Decided in the crawl discussion.
- **Guard change:** `crawl/guard.py` `FetchResult` now carries the bounded body and content type.
  The crawl worker ignores both new fields, so its behaviour is unchanged.
- **Fetch location:** URL fetch runs in the API process, as in the reference. Moving it to the worker is later.
- **Audit:** library creation writes an audit event with action `library_create`, as the reference does.

## Phase E slice 7: generation in the worker

Routes: `POST /api/v1/spines/{id}/generation-jobs` (202, queued), `GET /api/v1/generation-jobs/{id}`.
Code: `generation/pipeline.py` (prompt, parse, normalise, validate: no database), `generation/service.py`
(request, run, read), `worker.py` (dispatches `GENERATE_SPINE` with a provider).
Migrations: 0009 (worker grants), 0010 (queue kind), 0011 (worker UPDATE on `spine_versions.change_summary`
only, for row locks), 0012 (composite user keys on library tables).
Tests: `test_generation_pipeline.py` (9), `test_generation_api.py` (7). Related suites: 75 passed.

Deviations from the reference `generation/jobs.py`, `runner.py` and `generation_graph.py`:
- **No model provider yet.** `UnconfiguredProvider` fails closed. A Bedrock adapter needs your approval.
  Tests use a fake provider.
- **LangGraph wrapper deferred to Phase F.** The validation steps are plain functions here, so
  the worker does not depend on the agent layer.
- **No GENERATING state.** The reference inserts GENERATING, then DRAFT. The target inserts DRAFT in the
  same transaction. The status trigger blocks runtime writes to DRAFT.
- **No checkpoint.** The reference saves the raw model reply for retries. The target calls the model again.
- **Retries.** The reference marks "no valid rows" and missing inputs as terminal. The target retries
  them through the queue, up to its attempt limit. Errors stored are sanitised.
- **Job reads.** Requester or ADMIN only, as the reference. VIEWER gets 404 for another user's job.
- **Advisory lock.** Version numbering uses `pg_advisory_xact_lock` on the spine, not `SELECT ... FOR UPDATE`.
- **Schema guard.** `REPLACED_LIBRARY_TABLES` is excluded from the legacy tenant table list, because
  migration 0008 replaced those tables. Their replacements are tested in `test_spine_library_api.py`.
- **Queue read.** `read_job` now returns the payload, so the requester check can run.

## Phase E slice 8: review queue and user directory

Routes: `GET /api/v1/reviews/queue`, `GET /api/v1/directory/users?role=&include_inactive=`.
Service: `spines/reviews.py`. Tests: `backend/tests/test_reviews_api.py` (7 passed). Related suites: 99 passed.

Deviations and open questions:
- **Queue for ADMIN: OPEN QUESTION.** The reference route allows SME_REVIEWER and ADMIN. The reference's
  own capability golden (`parity/golden/contract.json`) gives ADMIN no `reviews.list_assigned`. The target
  follows the golden (SME_REVIEWER only), which fails closed. Decide which rule is correct.
- **submitted_at:** the target has no column for it. It comes from the latest `submit_for_review` audit event.
- **Directory role filter:** compares the membership role as text. Inactive users are returned only to ADMIN.
- **Directory fields:** id, name, email, role, is_active. No credential columns are selected.

## Phase E slice 9: admin review queue and approvals

- **Review queue for ADMIN: decided.** The user chose to allow ADMIN, matching the reference route.
  The capability `reviews.list_assigned` now lists SME_REVIEWER and ADMIN. The parity test records
  this as an intended divergence from the reference golden, which says ADMIN is refused.
- **Approvals.** Routes: `GET /api/v1/approvals?status=`, `POST /api/v1/approvals/{id}/approve` (body:
  the exact change). Service: `agents/approvals.py`. Capabilities `approvals.read` and `approvals.decide`
  (CREATOR owned spines, ADMIN all). Tests: `test_approvals_api.py` (7). Related suites: 83 passed.
- **Approval runs on the human-approver engine** (`SPINE_HUMAN_DATABASE_URL`). Agents cannot approve.
- **Once only:** a second approval of the same proposal returns 409. The governance table has no
  uniqueness rule for this, so the check is in the service.
- **Changed change is refused:** the governance gate returns APPROVAL_MISMATCH.
- **Not done: rejection.** The reference has REJECTED with a decision record. The target has no
  rejection table. Needs a schema decision before it is built.
- **Derived status:** PENDING, APPROVED, EXECUTED. The reference also has REJECTED, STALE and FAILED.
- **Issuer separation not applied.** The reference blocks a client credential's issuer from approving
  its proposals. The target records an agent name only.

## Phase E slice 10: rejection and the CRE 233-column workbook builder

**Rejection.** Migration 0013 adds `action_rejections`: human-approver writes only, bound to the
authenticated actor, one per proposal, immutable, refused once the proposal is approved. Routes:
`POST /api/v1/approvals/{id}/reject` (body: reason). Derived status REJECTED. Tests: `test_approvals_api.py`
(now 11 tests, all passing with the governance suite: 23).

**CRE workbook builder (INV-2, 233 columns).** Ported the database-free modules from the reference:
`export/cre/{builder,constants,exceptions,profile,resolve,template}.py`, `export/safety.py`, and the
assets (`CRE_USMO_Template_v1.xlsx`, `cre_usmo_v1.json`). Imports rewritten to `spine_platform`.
- **Parity:** `tests/test_cre_export_parity.py` rebuilds the workbook from the golden fixture rows and matches
  `parity/golden/cre.json` exactly, including the full sheet snapshot and content hash. 2 passed.
- **New dependency:** `openpyxl==3.1.5`, the version the parity golden was built with. Added to `pyproject.toml`.
  Please confirm this is acceptable.
- **Not wired to HTTP.** The reference export endpoint needs persisted concepts, USMO entries, catalogue
  alignments and K-12 subject names. Those tables and services are not ported yet, so the endpoint would
  produce unresolved values. The route stays unported until those slices are done.

**Stale national XLSX golden (open question).** `parity/oracle.py` imports `app.export.xlsx_builder` and
`app.export.csv_builder`, and `app/export/cre/readiness.py`. None of these exist in the current reference tree.
The national XLSX goldens cannot be regenerated from the current reference. The CRE golden matches, so only
the national XLSX parity is affected. Needs a decision: regenerate the goldens from the current reference, or
keep the existing ones as the contract.

## Phase E slice 11: crawl and evidence

Reference: `app/services/crawl/service.py`, `app/services/evidence/service.py`, and the crawl and evidence routes.

- **Crawls run on the worker.** `POST /api/v1/library/{source_id}/crawls` queues a `CRAWL_SOURCE` job (202). The worker reads the source, fetches it through the shared HTTPS-only guard, and writes a `crawl_results` row: READY with content and SHA-256, or FAILED with an error. Crawl results are immutable for the API role.
- **Only URL sources can be crawled.** Text sources return 422.
- **Fixed error text.** A FAILED crawl stores one of two fixed messages: "URL is not permitted by the crawl guard" or "source could not be read as text". The reference stores the raw exception text. Exception messages can name internal hosts or addresses, so the target does not store them.
- **Permissions.** Requesting a crawl needs `sources.mutate` (CREATOR, ADMIN). Reading crawls needs `sources.read` (CREATOR, SME_REVIEWER, ADMIN). VIEWER is refused.
- **Evidence is verbatim.** `POST /api/v1/spines/{id}/evidence` stores an excerpt only if it appears in the cited text after whitespace normalisation. The cited text is the READY crawl when `crawl_result_id` is given, otherwise the library source content. The excerpt is stored as the user gave it (trimmed). Evidence is provenance only and never changes Spine content.
- **Evidence permissions.** Adding evidence needs `spines.mutate_content`, and the service also requires the spine writer (CREATOR for owned spines, ADMIN). SME_REVIEWER is refused. Listing needs `sources.read`, so VIEWER is refused.
- **Excerpt rule matches the reference.** The reference (`app/services/evidence/service.py`) also requires a whitespace-normalised, verbatim match, so there is no deviation here.
- **Tests.** `backend/tests/test_crawl_evidence_api.py`: 11 pass. They cover queueing and role refusals, text sources refused, READY and FAILED outcomes with hash, fixed error text, cross-tenant 404, verbatim and paraphrased excerpts, crawl-to-source matching, and API-role immutability.
- **Related suites.** `test_crawl_evidence_api`, `test_crawl_guard`, `test_job_queue`, `test_generation_api`, `test_spine_library_api`, and `test_schema_guards` pass together (78 before the fixed-error change, which only affects the crawl path).

## Phase E slice 12: USMO registry and concepts

Reference: `app/services/usmo/{registry,concepts}.py`, `app/services/catalog/parsers.py`, `app/api/routes/usmo.py`. Model chosen by the user: the reference model, not the legacy `usmo_registry` baseline.

- **Tables (migration 0015, `db/usmo.sql`).** `usmo_entries` is tenant-scoped, unique on `(tenant_id, usmo_id)`, immutable, and written by the API role. `concepts` ties one `spine_rows` row to one `usmo_entries` row, with composite foreign keys, and is created as PROPOSED.
- **Human-only decisions.** A trigger allows a concept to move from PROPOSED to APPROVED or REJECTED only through the human-approver role, only as the authenticated actor, and only when no other column changes. The API role has no UPDATE grant on `concepts`.
- **Routes.** `GET /api/v1/usmo/entries` (`usmo_registry.read`: CREATOR, SME_REVIEWER, ADMIN). `POST /api/v1/usmo/entries/import` (`admin.usmo_registry.manage`: ADMIN only). `POST /api/v1/usmo/concepts` (`usmo.concept_propose`: CREATOR, ADMIN). `POST /api/v1/usmo/concepts/{id}/decision` (`usmo.concept_decide`: SME_REVIEWER, ADMIN, on the human engine).
- **Import rules.** A usmo_id is never generated. A usmo_id already in the tenant is refused, not overwritten. CSV and JSONL are parsed by a port of the reference parser, with a 1 MiB limit and no duplicate keys inside one file.
- **Deviation: new capabilities.** `usmo.concept_propose` and `usmo.concept_decide` are new. The reference uses different routes, so the parity golden has no entries for them. They are listed in the parity test's target-only set. `usmo.concept_decide` includes ADMIN, matching the reference service. This is the same kind of divergence as the admin review queue.
- **Deviation: no MCP credential guard yet.** The reference rejects `Bearer MCP_` credentials on writes to USMO, concepts and alignments. Those credentials do not exist in the target until Phase G (MCP). The guard must be added when MCP is mounted. Open item.
- **Deferred: alignments.** Alignments need tenant-scoped catalogue items. The legacy `catalog_items` table is global, so alignments wait for the catalogues slice.
- **Concept ownership.** Proposals check tenant membership and role only, not spine ownership. This matches the reference service. Open question for review.
- **Tests.** `backend/tests/test_usmo_api.py`: 9 pass. They cover admin-only import, duplicate and format refusals, reads by role, proposal and decision roles, the one-time human decision with no change after it, cross-tenant 404 for proposals and decisions, and API-role immutability. `test_identity_tokens.py` also passes with the two new codes, as do `test_schema_guards.py`, `test_spine_transitions.py` and `test_crawl_evidence_api.py` (87 tests in that run).

- **Concept ownership (decided).** A CREATOR may propose concepts on any spine row in their tenant, not only spines they own. The user confirmed this matches the reference. The open question above is closed.

## Phase E slice 13: catalogues and alignments

Reference: `app/services/catalog/service.py`, `app/services/usmo/concepts.py` (alignments), `app/api/routes/catalogs.py`. Reference model, as chosen for USMO and the library.

- **Legacy catalogue tables left in place.** The baseline's global `catalogs`, `catalog_versions`, `catalog_items`, and the other legacy catalogue tables are untouched (user decision: do not replace legacy tables; create new ones). Migration 0016 creates new tenant-scoped tables with new names: `tenant_catalog_versions`, `tenant_catalog_items`, and `alignments`. The reference-model names are not used because the legacy names are taken.
- **New tables.** `tenant_catalog_versions` (DRAFT then ACTIVE, once; only status and activated_at may change), `tenant_catalog_items` (immutable; `uri` must be http or https), and `alignments` (PROPOSED then human-decided, with the same trigger pattern as concepts). All are tenant-scoped with RLS and composite foreign keys.
- **Routes.** `GET /api/v1/catalogs/versions` (`catalogs.read`), `POST /api/v1/catalogs/versions/import` (`admin.catalogs.manage`, ADMIN, 201), `POST /api/v1/catalogs/versions/{id}/activate` (`admin.catalogs.activate`, ADMIN), `POST /api/v1/usmo/alignments` (`usmo.alignment_propose`: CREATOR, ADMIN, 201), `POST /api/v1/usmo/alignments/{id}/decision` (`usmo.alignment_decide`: SME_REVIEWER, ADMIN, human engine).
- **Deviation: `catalogs.read` widened.** The golden allows ADMIN only, but the reference route lets any member read. CREATOR and SME_REVIEWER now read so they can find items to align. VIEWER is still refused. This is recorded in the parity test's target-only set.
- **Deviation: new capabilities.** `usmo.alignment_propose` and `usmo.alignment_decide` are new, and are listed as target-only in the parity test.
- **Parser fix.** The USMO parser port now rejects non-http(s) `uri` values, as the reference does. It had been dropped in the first port.
- **Deferred.** The reference's K-12 taxonomy and the remaining catalogue import paths are not in this slice.
- **Tests.** `backend/tests/test_catalogues_api.py`: 6 pass. The local database was rebuilt from migrations to remove the earlier drop; local seed passwords were kept. They cover ADMIN-only import, bad files, reads by role, one activation by an ADMIN, cross-tenant 404, API-role immutability, and alignment proposal and decision rules. `test_identity_tokens.py` passes with the new capability set.

## Phase E slice 14: K-12 taxonomy

Reference: `app/services/taxonomy/{service,models}.py`, `POST /api/v1/usmo/taxonomy/import`. The K-12 spine generation (`app/services/k12/`, `app/api/routes/k12.py`) is not in this slice. It calls the LLM provider, which is still unconfigured.

- **Table (migration 0017, `db/taxonomy.sql`).** `tenant_taxonomy_nodes` is tenant-scoped, unique on `(tenant_id, taxonomy_type, code)`, and immutable. The legacy global `taxonomy` table is left untouched, as decided.
- **Routes.** `POST /api/v1/usmo/taxonomy/import` (`admin.usmo_registry.manage`, ADMIN only, 201), as in the reference. `GET /api/v1/usmo/taxonomy/nodes?taxonomy_type=` (`usmo_registry.read`) is an addition: the reference reads the K-12 subject list through another path, and the target needs one to read it.
- **Import rules.** Codes come from the file and are never minted. A duplicate code within one type is refused. An `is_active` value of false, 0, no or n creates an inactive node, as in the reference.
- **Helper.** `active_names(session, taxonomy_type)` returns active code to name inside the caller's tenant session. The K-12 generation step will use it.
- **Not in this slice.** Editing or deactivating nodes after import. The target's capability list includes lifecycle management, so this needs a design step.
- **Tests.** `backend/tests/test_taxonomy_api.py`: 8 pass (with the schema guards, 14 in total). They cover ADMIN-only import, bad type and file refusals, duplicates, the inactive flag, reads by role, cross-tenant isolation, the tenant-scoped helper, and API-role immutability.

**Open question (for the user).** Migration 0008 (library sources) dropped the legacy library tables when they were empty, which goes against "do not replace legacy tables". Should it be reverted, with the legacy library tables restored and the new library tables given new names?

## Phase E slice 15: enrichment, CRE and national exports, crosswalk, object-storage plan

- **Library tables.** The new library tables are `tenant_library_sources`, `spine_source_bindings`. The legacy `library_sources`, `library_source_revisions` and `spine_library_bindings` are left untouched, as decided. Migration 0008 no longer drops anything. This closes the open question in slice 14.
- **Legacy catalogue tables.** Also left untouched. The catalogue tables are `tenant_catalog_versions`, `tenant_catalog_items` and `alignments`. The local database was rebuilt from migrations, with seed passwords kept.
- **Bedrock provider (`llm/bedrock.py`).** Converse API through boto3, no new dependency. The model id and region come from `BEDROCK_MODEL_ID` and `AWS_REGION`. `AWS_BEARER_TOKEN_BEDROCK` is read by botocore and is never copied or logged. The provider fails closed when unset.
- **Model deviation.** `.env` sets `BEDROCK_MODEL_ID` to Haiku 4.5 (`anthropic.claude-haiku-4-5-20251001-v1:0`). The request named Haiku 5.5, and the user chose to keep Haiku 4.5 for now. Change the one setting to switch.
- **Provider deviation.** The architecture says Bedrock only, and the bearer token in `.env` is a Bedrock key, so the design holds. The bearer token is a long-lived secret in a local, gitignored file. Production must use IAM task roles, not a bearer token.
- **CRE export (`export/cre/service.py`, `GET .../cre-export`).** Same gates as the reference: reader role; viewers see PUBLISHED only; status APPROVED or PUBLISHED; mechanical check; blocking conditions return 409 with fixed codes only. Headers carry the SHA-256, row count and warning codes.
- **National export (`export/national_service.py`, `GET .../export/{csv|xlsx}`).** Same gates. CSV uses the existing 14-column builder. XLSX is ported from the reference's `build_xlsx`. The parity golden for national XLSX is still stale (see the earlier open question).
- **Crosswalk (`crosswalk/`).** Ships disabled behind `SPINE_CROSSWALK_ENABLED` (decision 8). Status is always available. Candidates and generate return 404 when disabled. Generate is admin-only and returns 501 when enabled, as in the reference.
- **Enrichment.** Port of the reference service and graph (`enrichment/`). Changes are proposed through `agents/governance.propose` (`UPDATE_ROWS`, one proposal per row), so they need human approval (INV-3, INV-6). Migration 0020. Routes: `POST /api/v1/spines/{id}/enrichment-jobs` (202) and `GET /api/v1/enrichment-jobs/{id}`. Worker dispatch wired for `ENRICH_SPINE`.
- **Enrichment deviations.** The reference copies a version for enrichment. The target does not: proposals only, because the invariant forbids agent writes to spine rows. The reference's refusal on approved CRE mappings is not ported, since nothing is copied. Retries after a partial proposal write can duplicate proposals, because each row is its own transaction. The reference's evidence model is absent, so the optional model excerpt is checked against the catalogue title.
- **Open: applying approved enrichment.** `agents/governance.commit_approved` takes an apply callable, but no approved `UPDATE_ROWS` change is written to `spine_rows` yet. The approval flow records approval only. Decision needed: which role writes the approved change, and whether a human-engine apply path is acceptable (the worker role has no UPDATE on spine rows, by design).
- **USMO normalisation.** The reference's USMO wording repair (`repair_usmo_wording`) sits in the K-12 fill logic. It is covered by the K-12 port, not a separate module. The `NORMALIZE_USMO` proposal action exists in governance.
- **Object storage.** Planning document only: `docs/PHASE-E-OBJECT-STORAGE-PLAN.md`. Nothing built or created in AWS. The reference has no S3 code.
- **Tests.** Enrichment: 22 pass with the governance suite (agent report). Export and crosswalk HTTP tests are in `tests/test_exports_api.py`; they pass as of slice 16.

## Phase E slice 16: K-12 generation wiring, worker provider, export test fixes

- **K-12 port (`k12/`).** Ported from the reference K-12 modules: build, fill, assessment, prompts and the generation run. The run is a plain function chain, not a LangGraph graph (deviation: the LangGraph layer is Phase F; the K-12 steps are deterministic before any model call).
- **Routes.** `POST /api/v1/spines/{spine_id}/k12-generation-jobs` (202, `generation.enqueue`, writers only) and `GET /api/v1/k12-generation-jobs/{job_id}` (`generation.read_status`; requester or ADMIN, else 404). The body is strict (`extra="forbid"`). `source_links` is a mapping of reference link keys to URLs, as the service expects; the service validates keys and URL length.
- **Worker.** `GENERATE_K12` dispatches to `run_k12_job`. The worker now gets the Bedrock provider from `provider_from_environment()`. When the provider is not configured, it is `None` and each model-backed job fails closed in `UnconfiguredProvider`.
- **Packaging.** `pyproject.toml` package-data now includes `spine_platform.k12` prompts (`prompts/*.txt`).
- **K-12 deviations to review.**
  - Advisory lock instead of `FOR UPDATE` when writing the new version (same single-writer intent; the reference uses row locking).
  - Taxonomy is used only for unknown-subject warnings; the subject is not blocking.
  - `usmo_id` is left blank on generated rows.
  - The crawl stage is not ported. URL extracts are reported as not read.
- **Open decision (K-12 ownership).** The K-12 writer check uses `require_spine_writer`, so a CREATOR must own the spine. The user's answer on concept ownership was that CREATOR is not limited to owned spines (mirrors the reference). Decide whether K-12 follows that answer or keeps the owner check.
- **Export tests fixed.** The seed for published rows runs under `SET LOCAL session_replication_role = replica` (superuser setup only), because the production trigger forbids rows in a PUBLISHED version. The CRE test now seeds one approved concept, an active `IND_AWS` catalogue item, an approved alignment, and a `K12_SUBJECT` taxonomy node. Its row-count assertion changed from `0` to `1`: the old value held only because nothing was seeded. The national export tests (`csv`, `xlsx`, viewer and draft gates) pass with the real data path.
- **Tests added.** `tests/test_k12_api.py` (4 pass): creator queues and reads; viewer refused (403); other tenant refused (404) on queue and read; unknown body fields refused (422).
- **Open question (apply step).** Unchanged from slice 15: approved enrichment is not yet written to `spine_rows`.

## Phase E slice 17: decisions, approved enrichment apply, invariant tests, cleanup

- **Decision: K-12 ownership.** A CREATOR must own the spine to request K-12 generation. This matches the owner-only writer check. It is the user's decision, and it differs from concept proposals, where the user chose no owner restriction.
- **Decision: enrichment apply.** The applicable roles write approved changes. Approved enrichment is applied only through `POST /api/v1/approvals/{proposal_id}/apply` (`approvals.decide`; CREATOR for owned spines, ADMIN for all). The apply goes through the human approver engine, via `governance.commit_approved`, which checks approval, exact change, content revision and one-time execution.
- **Database guard.** Migration 0021 (`enrichment_apply.sql`) grants the human approver role UPDATE on the two reference columns only. Migration 0022 (`enrichment_apply_guard.sql`) replaces the guard function. Rules:
  - An ordinary edit that leaves the reference columns alone is unchanged. The authoring path keeps its behaviour.
  - A human session may not change a reference column outside an approved apply.
  - During an approved apply, only the two reference columns may change, and only for the row named by an approved `UPDATE_ROWS` proposal on the same version.
  - Approved and published versions stay immutable through `protect_version_content()`.
  - The worker and API roles have no UPDATE grant for the reference columns through this path.
- **Deviation: revision.** The apply does not bump `content_revision`. Several enrichment proposals from one job share the same expected revision, so bumping it on the first apply would make the rest stale. Fix this if the user wants a revision bump per apply.
- **Earlier defect, fixed.** The first version of the guard rejected every `spine_rows` update from the API role, which broke authoring edits. Migration 0022 fixes it. The guard trigger is named `zz_enrichment_apply_guard` so it runs after `immutable_rows`, which means approved versions report the immutability error.
- **Invariant tests.** `tests/test_invariants.py`:
  - INV-1: a query with no tenant filter returns only the caller's rows (RLS).
  - INV-2: the national header is 14 columns; the CRE profile declares 233. Byte-level comparison is `test_cre_export_parity.py`.
  - INV-3 and INV-6: the worker and API roles cannot insert an approval. The full flow is in `test_enrichment.py` and `test_enrichment_apply.py`.
  - INV-4: an approved version's rows cannot be changed.
  - INV-5: every `/api/` route declares a capability. The one exception is the local login route, which has no session before it.
  - INV-7: a secret scan of all non-ignored repo files finds no AWS keys, secrets, bearer tokens or private keys.
  - INV-8: no replica, Multi-AZ or failover settings in the infra folder. The network template check is `infra/tests/test_network.py`.
  - INV-9: the capability map uses only CREATOR, SME_REVIEWER, ADMIN and VIEWER.
- **Export test expectation.** The CRE test expects `X-CRE-Row-Count: 1` (was `0`). The seed now has one approved concept, which is the correct count.
- **Cleanup.** Existing Application was deleted at the user's request. It was gitignored and untracked, and no target code or parity tooling read from it. This is permanent. Reference Code is kept: it is the parity oracle source, and `parity/oracle.py` and `parity/refresh_goldens.py` read from it.
- **Process.** PID 17636 (`ruff.exe`, started 09:46) held a file in Existing Application. It was stopped at the user's request before the folder was deleted.
- **Local database.** Migrated to `0022_enrichment_apply_guard`. The seed accounts are unchanged.

## Phase F slice 1: supervised alignment agent, tenant-safe checkpoints, approval boundary

**Scope.** First slice only. Built: the LangGraph supervisor, one specialist (catalogue alignment), typed tenant-bound tools, and a tenant-aware PostgreSQL checkpointer. Not built in this slice: the generation, source/evidence, USMO normalisation and review-assistant specialists; LangSmith (on hold by user decision); Ollama (optional, admin-only, not in this slice).

- **Checkpointer (`agents/checkpoints.py`, migrations 0023 and 0024).** `TenantCheckpointSaver` implements the LangGraph `BaseCheckpointSaver` on the application's own tables, `agent_checkpoints` and `agent_checkpoint_writes`. No provider-created checkpoint tables are used, as the phase plan requires. Both tables use FORCE RLS and are append-only (`reject_historical_mutation`). The worker role has SELECT and INSERT only. No new dependency: the LangGraph base classes and the JSON-plus serializer are already installed.
- **Deviation: foreign key dropped (0024).** LangGraph logs pending writes before the checkpoint they belong to is saved, so a composite foreign key from writes to checkpoints fails on every run. Tenant isolation rests on RLS and the tenant-first primary key.
- **Specialist (`agents/alignment.py`).** The supervisor reads candidates (approved concepts on the version's rows, items in active catalogue versions) through RLS, then routes to the alignment node. If there are no candidates, it ends without a model call. The model is called through the injected `ChatProvider` only.
- **Candidate-only identifiers.** A proposal is kept only if its concept ID and catalogue-item ID are in the candidate lists and its alignment type matches the pattern. Anything else is dropped and counted. Tests cover an invented concept, and an item from another tenant.
- **Tools.** `TOOL_NAMES` lists `read_alignment_candidates` and `propose_alignment`. A test checks that no tool name contains approve, commit, publish, mint, decide or apply.
- **Proposals.** Each proposal is an `ActionProposal` with action `ALIGN_CATALOGUE`. Nothing is written to `alignments`.
- **Approval boundary (tests).** Without a human approval, commit is refused (`NOT_APPROVED`). An approval of an altered change is refused (`APPROVAL_MISMATCH`). A second commit is refused (`ALREADY_EXECUTED`). A commit under another tenant returns 404. A provider that is not configured fails closed, and no proposal is written.
- **Checkpoint resume (tests).** A thread resumes only inside its own tenant. Another tenant gets nothing from `get_tuple` or `list`. The worker cannot update checkpoint rows.
- **Open gap: applying an approved `ALIGN_CATALOGUE`.** `commit_approved` has no apply function for this action yet. An approved alignment therefore cannot be committed. The human-only `alignments` write path needs a design before it is built. The apply step is the next item.
- **Tests.** `tests/test_agent_platform.py`: 8 pass.

## Phase F slice 2: ALIGN_CATALOGUE apply, supervisor specialists

- **Apply design (best approach chosen).** Alignments stay human-authored. The API still creates alignments only as PROPOSED, and a human still decides them. The only new path is an apply: a human approver session, inside an apply for an approved `ALIGN_CATALOGUE` proposal, creates the alignment directly as APPROVED. The database checks the approval, the exact concept, catalogue item and alignment type, that the concept is APPROVED on the same version, and that the insert is not a duplicate (migration 0025). The applying human is recorded as creator and decider. The approval itself is still a separate human act.
- **Governance change.** `commit_approved` takes an optional `actor_id`, so trigger checks see the applying human. Previously the transaction had no actor.
- **One apply entry point.** `agents/apply.py` routes an approved proposal to the enrichment or alignment apply by its action. The approval route calls it. Actions with no apply step (`NORMALIZE_USMO`) return 409 `NOT_APPLICABLE`.
- **Specialists (`agents/specialists.py`, `agents/supervisor.py`).** Four tasks run under one LangGraph supervisor, with tenant-scoped checkpoints:
  - `alignment`: proposes ALIGN_CATALOGUE from candidate lists (slice 1).
  - `usmo`: proposes NORMALIZE_USMO new titles. It may only name USMO entries that the application listed as candidates (approved concepts on the version). Titles are 1 to 500 characters and must differ from the current title. Nothing applies it yet.
  - `review`: read-only mechanical check of the version's rows, reporting counts and warnings. No model call.
  - `evidence`: read-only list of evidence IDs linked to the version. No model call.
- **Not built.** Applying an approved NORMALIZE_USMO change. It needs a design for how a human-approved title reaches the registry, which is append-only. The generation specialist is not wrapped in the supervisor: generation already runs as the worker's GENERATE_SPINE job, and a draft is not approved content, so I did not add a second path. Source-linking for evidence is read-only, and the source-linking write remains the existing API route.
- **Grants (migration 0026).** The worker can read `usmo_entries`, `spine_version_evidence` and `evidence`. It cannot write them.
- **Tests.** `tests/test_alignment_apply.py` (7 pass) covers the apply: approval required, exactly once, role and tenant refusal, a direct APPROVED insert refused outside an apply, a mismatched insert refused inside one, and no worker write. `tests/test_specialists.py` (8 pass) covers the tool surface, the read-only review and evidence tasks, candidate-only USMO proposals, non-applicability of NORMALIZE_USMO, unknown-task refusal, and tenant isolation.
- **Correction: module name and an accidental overwrite.** The task supervisor in this slice was first written to `agents/supervisor.py`. That path already held the committed supervisor (`SPECIALISTS`, `build_supervisor(tools)`, and `tests/test_supervisor.py`), so the write replaced it in the working tree. The committed file is restored, byte for byte, from git. The new task supervisor lives in `agents/task_supervisor.py` (`run_task`), and `tests/test_specialists.py` imports it from there. The committed supervisor tests pass alongside the new ones (33 passed across the four agent test files).

## Phase G slice 1: MCP mount, bearer auth, read tools

- **Mount.** The MCP server is mounted on the API at `/mcp/` (trailing slash; the mount serves the streamable HTTP endpoint at its root). Its session manager runs inside the app lifespan, so tests and callers must start the app with `with TestClient(app)` or the ASGI lifespan.
- **Deviation: authentication.** The reference runs its own OAuth (`/authorize`, `/token`, `/register`, protected-resource metadata). The target does not copy that. MCP calls use the same bearer tokens, host rules, `X-Tenant-Id` rules and `spines.read` capability as REST (`_mcp_authenticate` in `main.py`). Reason: one identity model (PRD decision, local login for now, Cognito later). The OAuth discovery routes are not built and are not needed by local clients.
- **Deviation: DNS rebinding protection off.** The SDK's host-header check is disabled for this mount. Host binding is enforced by `AuthService` (API host or tenant subdomain only), which is stricter than the SDK list for this deployment.
- **Deny by default.** `MCPAuthMiddleware` refuses any `/mcp` request without exactly one bearer header, a valid token, and exactly one `Host` header. Unknown `X-Tenant-Id` values are refused with `TENANT_DENIED`.
- **Read tools (4 of 12).** `get_spine`, `list_subjects`, `find_rows`, `get_rows`. Each runs in a tenant-scoped session with the same reader rules as REST (viewers see published versions only). Limits match the reference (`LOOKUP_CAP` 200).
- **Deviation: `get_spine` fields.** No `output_profile` or `enrichment_status` yet. Both need the enrichment and output-profile reads, which are not ported in this slice.
- **Deviation: row fields.** Rows return the 14 national fields plus `id` and `row_order`. Reference K-12 metadata (`k12_fields`, `usmo_objectives`) is not returned yet.
- **Not built in this slice.** The unpack session tools (`start_unpack_session`, `get_next_batch`, `commit_batch`, `get_session_progress`, `abort_session`), the write tools (`update_rows`, `replace_selected_rows`, `delete_subjects`) and the session tables. Writes will become ActionProposals requiring human approval, as decided, which differs from the reference's direct write after chat confirmation.
- **Dependency pins.** `mcp==2.2.0` is in `backend/pyproject.toml`. It is installed with `fastapi==0.115.12` (the reference pin), which keeps `starlette` at 0.46.x.
- **Route tests updated for the mount.** `tests/test_skeleton.py`: `/mcp/` without a token now returns 401 (it was 404 before the mount). The every-route check accepts the `/mcp` mount, which has its own middleware tests.
- **Tests.** `tests/test_mcp_reads.py` (9 pass): no bearer and invalid token refused; creator reads spine and subjects; find and get rows return the current version; an id off the current version is refused; cross-tenant read refused; tenant header for a non-member refused; viewer sees published spines only; invalid UUID gives `VALIDATION_FAILED`.

## Phase G slice 2: unpack cursors (read side), commit gate

- **Tools added (5).** `start_unpack_session`, `get_next_batch`, `get_session_progress`, `abort_session`, and `commit_batch`. Tool count is now 9 of 12. The write tools `update_rows`, `replace_selected_rows` and `delete_subjects` are not built.
- **Cursor table (migration 0027, `tenant_unpack_sessions`).** Tenant-scoped with forced RLS, composite foreign keys to spines, versions and memberships, one open cursor per spine (partial unique index), and grants to the API role only. Nothing is granted to the worker or approver roles.
- **Name conflict found and corrected.** The reference baseline already defines a legacy table `spine_unpack_sessions` with the same purpose. The first migration reused that name, and the test run caught it. Per your rule the legacy table is kept as is. The new table uses the `tenant_` prefix, as the catalogue tables do. Its columns and constraints differ (composite tenant keys, no legacy foreign keys).
- **Local database rebuilt.** While resolving the conflict I dropped the local copy of the legacy table (it had no rows). I then rebuilt `spine_local` from the baseline with `init`, `migrate` and the seed script. The legacy table is back with the same definition. The local data was seed data only. The seed passwords file was kept.
- **Owner-only cursors.** A cursor can be read, advanced or aborted only by the user who opened it. Others get `NOT_FOUND`.
- **Opening a cursor.** CREATOR on a spine they own, or ADMIN. Viewers and SME reviewers get `FORBIDDEN`. Only a draft current version can be opened (`NOT_PATCHABLE` otherwise). Same user and subject returns the open cursor. A different user or subject gets `SESSION_OPEN`.
- **Batches.** 200 rows per batch, as the reference. `get_next_batch` does not advance until the batch is committed. A removed source row returns `VERSION_CONFLICT`.
- **Deviation: `commit_batch` refused.** It returns `NOT_AVAILABLE` and changes no rows. Committing a batch writes spine rows, so it needs the approval flow (an ActionProposal with an apply step), which is not built. The reference writes directly after chat confirmation.
- **Deviation: error details.** `SUBJECT_NOT_FOUND` does not list the available subjects in `details`, because the core error type has no details field yet. Call `list_subjects` instead.
- **Deviation: empty batch shape.** A finished or aborted cursor returns a batch with `status`, `batch_id` null and an empty `rows` list.
- **Open question for you.** The legacy `spine_unpack_sessions` table still exists and is unused by the new code. Whether to retire it later is your decision, not part of this slice.
- **Tests.** `tests/test_mcp_unpack.py` (10 pass): cursor opens and batch reads; same request returns the same cursor and batch; a second user cannot open one (`SESSION_OPEN`); another user cannot read or abort someone else's cursor; another tenant cannot open or read one; viewer refused; published version refused; subject and unknown subject; abort; `commit_batch` refused with no row change.

## Phase G slice 3 status: write tools not built (Phase G open)

- **Decision (user).** The four write tools (`update_rows`, `replace_selected_rows`, `delete_subjects`, `commit_batch`) will be built with full reference parity, and each write becomes an approved proposal before it is applied.
- **Current state.** `commit_batch` refuses with `NOT_AVAILABLE` and changes no rows. `update_rows`, `replace_selected_rows` and `delete_subjects` are not registered. Phase G is open.
- **Work remaining for the write side.** The reference write path is about 1,000 lines. It covers revision-guarded row writes, course-ID allocation, row renumbering, row audit and the per-field merge (blank legacy columns on the K-12 profile, server-only K-12 metadata, certificate relationships, USMO objectives). The target rows store the national fields plus `certificates`, so each rule needs mapping to the target schema, not copying.
- **Governance design.** A new `MCP_WRITE` proposal action carries the exact change. A human approves it through the existing approval route. Apply runs through `commit_approved` under the human approver role. A database guard on `spine_rows` lets the approver role insert, update or delete only inside an approved apply for that version. Grants and guard are new migrations.
- **Planned sub-slices.** (1) `update_rows` with its field rules, proposal, approval, apply and guard, with tests. (2) `delete_subjects`. (3) `replace_selected_rows` and `commit_batch` with span replacement and course-ID allocation. Then the Phase G exit tests: tool-contract parity, cross-tenant write refusal, approval checks and revision conflicts for all tools.
- **Phase H.** Not started. It follows the Phase G exit, per the phase plan.
- **Formatting.** `ruff format` changed whitespace only in `alembic/versions/0024_checkpoint_writes_no_fk.py` and in the new test and MCP files. No behaviour change.
- **Full suite.** 476 passed, 0 failed, run before the formatting-only changes listed above.

## Phase G slice 4: update_rows through human approval

- **Tool.** `update_rows(spine_id, expected_revision, rows)` proposes an overwrite of existing rows on a draft version. Every row needs its `id` and all 14 national fields. Nothing is written at proposal time.
- **Proposal.** Action `MCP_WRITE` (migration 0029 extends the action check from 0002). The proposal stores the exact change, including `requested_by`. Validation at proposal time: writer rule (CREATOR on owned spines, or ADMIN), draft status, revision match, no open unpack cursor, every row on the version, no repeated course ID, no course ID taken by another row, and the REST field rules (`validate_fields`).
- **Approval.** Through the existing approval route, by exact change. The DB guard rejects any apply that does not match.
- **Deviation: four-eyes.** The requester cannot approve or apply their own MCP write (`SELF_APPROVAL`). The reference lets the user confirm in chat. The approval capability is held by CREATOR (owned spines) and ADMIN, so without this rule a creator could approve their own change.
- **Apply.** Runs under the approver role through `commit_approved`. It updates the 14 national fields, bumps `content_revision` once, and writes audit event `MCP_ROWS_UPDATED`.
- **Database guard (migrations 0028 and 0030).** The approver role gets column-level UPDATE on the 14 national fields and on `content_revision`. The guard allows row changes only inside an approved `MCP_WRITE` apply, for rows the approval names. Outside an apply, approver changes are refused. Enrichment apply keeps its original rules and messages.
- **Revision ordering.** `commit_approved` checks revision before it checks "already executed". A second apply is therefore refused with `REVISION_CONFLICT`, not `ALREADY_EXECUTED`. Both refuse; nothing is written twice. The test accepts either.
- **Not built here.** `replace_selected_rows`, `delete_subjects` and `commit_batch` apply (sub-slices 2 and 3). Their tools still return `NOT_AVAILABLE` or are not registered. Enrichment-running checks from the reference (`ENRICHMENT_RUNNING`) are not ported yet. Fields that the reference writes for K-12 and USMO (`k12_fields`, `usmo_objectives`) are not writable through this path, because the target rows do not store them yet.
- **Tests.** `tests/test_mcp_update_rows.py` (16): proposal writes nothing; apply without approval refused; requester cannot approve; exact approval and apply writes the row, bumps the revision once and writes audit; altered change refused; revision change after approval blocks apply; second apply refused; viewer and other tenant refused; stale revision, duplicate course ID, row off the version, and incomplete row refused; the approver role cannot write rows outside an approved apply (database check).
- **Test seeding bypass (`tests/test_spine_transitions.py`).** The test setup connects as the schema owner, which inherits the approver role. The stricter approver rule therefore refused its two direct seed updates. Those two statements now run with `session_replication_role = replica`, as the export tests already do for seeding. Approver sessions in the app are not affected.
- **Full suite, this slice.** 489 passed and 1 failed (the seed case above). After that fix, the file passes 12 of 12. The full suite has not been rerun since the fix.

## Phase G slice 5: delete_subjects through human approval

- **Tool.** `delete_subjects(spine_id, expected_revision, subjects)` proposes deleting every row whose subject matches (trimmed, case-insensitive, as the reference). Then the kept rows are renumbered 1..n. Nothing is deleted at proposal time.
- **Proposal.** Action `MCP_WRITE`, operation `delete_subjects`. The change stores the canonical subject names, the row IDs to delete, and the kept row IDs in their current order. Validation: writer rule, draft status, revision match, no open unpack cursor, at least one subject, every subject present on the version (`SUBJECT_NOT_FOUND` otherwise).
- **Apply.** Under the approver role, via `commit_approved`: delete the approved rows, check that the kept rows are still in the approved order (otherwise `REVISION_CONFLICT`), renumber them in two steps so `row_order` never collides, bump `content_revision` once, and write audit event `MCP_SUBJECTS_DELETED` with the subjects and the count. The reference writes one `ROW_DELETED` audit per row. This slice writes one event per approved delete, with the row count. Per-row audit is not ported.
- **Guards (migrations 0031 and 0032).** The approver role may delete only rows that an approved `delete_subjects` proposal names, inside its apply (`zz_mcp_delete_guard`). It may change only `row_order` on kept rows that the approval lists. It has UPDATE on `row_order` and DELETE on `spine_rows`, granted only for this use. Outside an apply, approver deletes are refused. Other roles keep their existing grants.
- **Same four-eyes rule as update_rows.** The requester cannot approve or apply their own delete (`SELF_APPROVAL`).
- **Deviation: `SUBJECT_NOT_FOUND` details.** The reference returns the available subjects in `details`. The core error type here has no details field yet, so the message names the unknown subjects only. Use `list_subjects` to see the rest.
- **Not built.** The reference's `ENRICHMENT_RUNNING` check is not ported, as for update_rows.
- **Tests.** `tests/test_mcp_delete_subjects.py` (10): proposal writes nothing; unknown or empty subjects refused; viewer and other tenant refused; stale revision refused; apply without approval refused; requester cannot approve; altered delete not approvable; approved delete removes the subject and renumbers the rest, with one revision bump and one audit event; second apply refused; the approver role cannot delete outside an approved apply (database check).

## Phase G slice 6: replace_selected_rows and commit_batch through human approval

- **Tools.** `replace_selected_rows(spine_id, expected_revision, source_row_ids, rows)` and `commit_batch(session_id, batch_id, rows)`. Both propose only. Nothing changes until a human approves the exact plan. `commit_batch` no longer returns `NOT_AVAILABLE`. It returns a proposal.
- **Plan (reference `_replace_span`).** Source rows missing from the payload are deleted. Rows without an `id` are new and always get fresh course IDs (the payload value is ignored, as in the reference). Written rows sit where the first source row was. Kept rows keep their order. The plan is computed at proposal time and stored in the proposal, so the approver sees the exact IDs, including the fresh course IDs.
- **Course IDs (ported).** The target had no allocator. Port of the reference rule: `CTE-<cluster_code>-<pathway_code>-NNN`, or `K12-...` for the `k12-usmo-v2` profile. Next number after the highest existing one, 3-digit padding. The K-12 profile string is defined in `mcp/replace.py`, not imported.
- **Deviation: payload contract.** Every payload row needs all 14 national fields, as `update_rows` does. The reference accepts partial payloads for new rows. New rows may omit `course_id_national` (it is allocated).
- **Deviation: duplicate source IDs.** Refused with `DUPLICATE_ROW_ID`. The reference does not check this.
- **Deviation: subject lock (`commit_batch`).** A row whose `competency_domain` differs from the session subject is refused with `SUBJECT_MISMATCH` at proposal time. The reference forces the value in the apply step. The target refuses, so the approver never sees a row they would be overriding.
- **Cursor advance.** Applied in the same transaction as the row writes. It moves `next_index`, `open_batch_id`, `status` and `content_revision` on the session. The approver role gets SELECT and UPDATE on those columns only (migration 0033).
- **Session checks.** `commit_batch` refuses when the session is not open (`SESSION_NOT_OPEN`), when the batch is not the open one (`BATCH_ALREADY_COMMITTED`), when the session belongs to another user (404), when the spine version changed (`VERSION_CONFLICT`), or when the revision differs from the session's (`CONFLICT`). The apply also re-checks the cursor, so a cursor that moved after approval refuses with `REVISION_CONFLICT`.
- **Database guard (migration 0033).** The approver role gets column-level INSERT on `spine_rows`. A new `BEFORE INSERT` trigger (`zz_mcp_insert_guard`) allows an insert only for a row named in an approved span proposal's `new_row_ids`. The row update rule and the delete rule now also cover `replace_rows` and `commit_batch`.
- **Not ported (open items).** Enrichment-running check. Per-row audit: one `MCP_ROWS_REPLACED` or `MCP_BATCH_COMMITTED` event is written per approved apply, with counts and IDs, not one per row (acknowledged by the user). `SUBJECT_NOT_FOUND` does not list the available subjects (the error type has no details field; acknowledged). K-12 fields are written through MCP in slice 7 below.
- **Cursor guard (migration 0034, resolved).** The approver role may change the session cursor columns only inside an approved `commit_batch` apply for that same session (`zz_mcp_cursor_guard`). The API role is not limited. Approved by the user.
- **Test-only seed bypass.** Schema-owner seed blocks that insert into `spine_rows` now run `SET LOCAL session_replication_role = replica`. The owner inherits the approver role, so the new insert guard would otherwise refuse the seed. Same bypass as the earlier transitions seed. Touched: `test_enrichment.py`, `test_spine_core_api.py`, `test_spine_transitions.py`, `test_spine_export.py`, `test_mcp_update_rows.py`, `test_mcp_delete_subjects.py`.
- **Test changed.** `test_mcp_unpack.py::test_commit_batch_without_rows_is_refused_and_changes_nothing` (was `NOT_AVAILABLE`) now expects `ROWS_REQUIRED` for an empty payload. The stub it tested no longer exists.
- **Tests.** `tests/test_mcp_replace_rows.py`: proposal writes nothing and plans the span; apply without approval refused; requester cannot approve; approved replace writes the plan and bumps revision once; source rows left out are deleted; stale revision refused; viewer and other tenant refused; payload row outside the selection refused; source row not on the version refused; replace refused while an unpack session is open; approver cannot insert outside an approved apply; commit applies after approval and advances the cursor to completed; commit refuses a batch that is not open; commit refuses a row of another subject.

## Phase G slice 7: K-12 fields through MCP

- **What is ported.** `k12_fields`, `usmo_objectives` and the certificate values on `update_rows`, `replace_selected_rows` and `commit_batch`. Port of the reference rules: server provenance (`source_evidence`, `generated_fingerprint`, `alignment_locked`, `*_alignment`) is read but never written, and an echo of it is ignored. `cert__<key>_id/_text/_uri` go to the `certificates` column. `cert__<key>_relationship` stays in `k12_fields`. Unknown keys are refused with `VALIDATION_FAILED`. Stored relationships not sent in a write are kept. A write without `k12_fields` keeps the stored value.
- **Where.** `spine_platform/k12/fields.py` (rules), `spine_platform/mcp/rowcols.py` (column lists and JSON binding), and the proposal step of `writes.py` and `replace.py`. Each proposal stores the resolved final values, so the approver sees exactly what will be written.
- **Read shape.** `get_rows` and batch reads return `k12_fields` (flattened, server provenance removed, `null` when the row has no K-12 data) and `usmo_objectives` (list or `null`), as the reference read does.
- **Guards and grants (migration 0035).** The approver role gets UPDATE and INSERT on the three JSON columns. The row rules from 0033 limit which rows it may touch, as for the other columns.
- **Deviation: the target REST path.** The target's REST row update writes only the 14 national fields. It still does not write K-12 fields. The MCP path now does. This is a known gap on the REST side, not something Phase G changes.
- **Tests.** `tests/test_mcp_k12.py` (5): get_rows returns flattened K-12 without provenance; a write keeps provenance, moves certificate values and keeps relationships, and the approved apply stores them; unknown key refused; `usmo_objectives` must be a list of strings; the approver cannot write the K-12 columns directly.

## Phase G closed

See `docs/PHASE-G-REPORT.md`. Final full suite 520 passed, 0 failed. Parity 21 passed. Secret scan clean.

## Phase H slice 1: backend read shapes for the reference UI

- **Spine list (`GET /api/v1/spines`)**: now returns the reference envelope `{items, total}` with
  `limit`, `offset`, `status`, `q`, `cluster`, `pathway`, `sort` filters. Deviation corrected to
  the reference: CREATOR sees only spines they created, SME_REVIEWER sees assigned or reviewed
  non-draft spines, VIEWER sees published spines only, ADMIN sees all in the tenant. The earlier
  target behaviour (all tenant spines for CREATOR and SME) was wider than the reference.
  Unpack status reads the target's `tenant_unpack_sessions` (MCP cursors). The reference reads
  `spine_unpack_sessions`; that legacy table is kept but not used by new code. Logged as an
  open mapping.
- **Library list (`GET /api/v1/library`)**: now returns `{items, total}` with `limit`, `offset`,
  `category`, `crawl_status`, `source_key`, `q`, `active`, `usable` filters. Migration 0036 adds
  the reference list columns to `tenant_library_sources` (additive; legacy tables untouched).
  Existing text and URL rows get `name` from `title`, `crawl_status = DRAFT`, `is_active = true`,
  and `category`, `state_code`, `source_key`, `item_count` NULL. Crawling is not built, so only
  the list and filter shape are ported. Deviation: `cluster` and `pathway` filters are not
  offered on the library list, because the target library has no spine-level classification.
- Reference `usable` rule kept: active, a successful revision, and at least one item.

## Phase H slice 2: assigned reviews (reference shape)

- Added `GET /api/v1/reviews/assigned` with the reference envelope `{items}`. It returns the
  SME's active SME reviews (PENDING or IN_PROGRESS), oldest first, for SME_REVIEWER only.
  `GET /api/v1/reviews/queue` (version-based, Phase E) is kept unchanged so existing callers
  still work.
- **Open gap**: the target does not create `reviews` rows yet. Assignment and submit do not
  write them, so `/reviews/assigned` returns empty until review creation and the review
  lifecycle (start, comments, approve, request changes) are ported. Tests seed rows directly.
- Tenant scoping: `reviews` has `tenant_id` under RLS in the database. The legacy schema JSON
  (`db/legacy_schema.json`) omits it, so that file is out of date for this table.

## Phase H slice 1: frontend (reference UI on target identity)

- **Stack**: the target keeps Next 16 and React 19 (and ESLint 9). The reference uses Next 14,
  React 18 and ESLint 8. Deviation: the reference UI components and hooks are ported onto the
  newer stack. Tailwind 3.4, Radix, shadcn components, TanStack Query and sonner are as the
  reference uses them.
- **Identity**: the dev header (`X-Dev-User-Id`) and the dev user picker are removed. The API
  client sends `Authorization: Bearer` and `X-Tenant-Id` from the target `AuthProvider`.
  `useIdentity()` keeps the reference surface and reads from `useAuth()`. A 401 fires the
  target's unauthorized event.
- **Routes**: ported pages use target routes only. `/api/v1/spines`, `/api/v1/library`,
  `/api/v1/reviews/assigned`. `hooks/use-api.ts` is pruned to the eight hooks the ported pages
  use. The reference's other hooks (generation, crosswalk, catalogue, admin) are not ported.
- **Removed from slice 1** (needs a target route or a later slice): spine import dialog and
  spine delete action, change-password dialog, unpack activity toaster, static-export dynamic
  detail fallback, reference dashboard (home redirects to `/spines/`).
- **Home redirect** is a client `router.replace`. A server `redirect()` in the static export
  produced an error shell without the app's root document.
- **Fonts**: the reference loads Inter from Google Fonts at build time. Dropped, so the build
  does not need the network. The system font is used.
- **Styles**: the reference theme (`app/theme.css`) is added beside the target's `globals.css`.
  The reference base layer sets `html, body { overflow: hidden }`, which the full-height app
  shell needs. Effect on the target's login page is not yet checked in a browser.
- **Toaster**: `next-themes` is not installed, so the sonner toaster is pinned to light. The
  shadcn `use-toast` toaster is removed (unused).
- **Lint**: four `react-hooks/set-state-in-effect` findings are suppressed at the call site,
  each with a reason: library prefill, spine status URL sync, mobile drawer close, and
  `window.location` read after hydration. Sign-out keeps the reference's hard navigation
  (`window.location.href`) on purpose.
- **Removed target files**: `components/AppHeader.tsx` (replaced by the reference app shell),
  `components/ui.tsx` (renamed to `not-yet-available.tsx` to avoid a clash with `components/ui/`).
- **Tests**: `npm test` (static hosting) passes. Role and tenant-switching frontend tests are
  not written yet. They are an open Phase H exit item.
- **Checks run**: typecheck, lint (max-warnings 0), Prettier check, production build
  (static export, 5 routes), `npm test`. Backend API smoke test against the restarted server:
  login, `/spines`, `/library`, `/reviews/assigned` return the envelopes, and role rules hold.
  Not yet checked in a browser.

## Phase H: frontend tests added

- Vitest (jsdom) unit tests in `frontend/tests/unit/` (13 tests): API client identity headers
  (bearer and tenant header, none when signed out, tenant header changes on switch, 401 fires
  the unauthorized event); session storage (tenant switch replaces the stored tenant, no
  localStorage use, expired session cleared); SME review queue role gating (only SME_REVIEWER
  requests assigned reviews; CREATOR, VIEWER and ADMIN see the not-SME notice; error state).
- `npm test` runs the existing static-hosting test and then Vitest.
- **Still open for Phase H exit**: a browser check of the ported pages (login, spine list,
  library, reviews, tenant switch). No browser tool was available in this session.

## Phase H closed (with one exception)

- Browser check run (see `docs/PHASE-H-REPORT.md`). Fixed: API base URL, early unauthenticated
  requests and hydration mismatch (auth gate in `app-providers.tsx`), sign-out button style.
- **Exception**: tenant switching is not browser-verified. All seeded accounts have one tenant.
  Covered by unit tests only. Needs a second tenant membership in the local DB (approval needed).

## Open items closed (final pass)

- **SME review rows**: submit now creates one PENDING SME review for the assigned SME (reference
  rule in `SpineService.submit`). Resubmit after changes reuses the pending review. Test:
  `test_submit_creates_one_pending_sme_review_for_the_assigned_reviewer`. Approve, request-changes
  and comment actions on reviews are still not ported; the queue now shows real submissions.
- **Nav**: only ported pages appear (Spines, Source Library, SME Reviews, Published). Dashboard,
  Create Spine, admin pages and USMO/Catalogs are hidden until ported. The Create Spine button on
  the spine list is removed for the same reason.
- **Tenant switching browser check**: still open. It needs a second tenant membership for a test
  account in the local database, which needs your approval.
