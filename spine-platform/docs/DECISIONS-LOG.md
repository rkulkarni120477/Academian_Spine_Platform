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
