# Cutover and rollback plan (planning only, not executed)

Status: draft for review. Nothing in this document is approved for execution. Deploying,
creating AWS resources, migrating real data, or switching traffic each need a separate,
explicit approval from the owner.

## 1. What exists today (read this first)

| Area | Built in the repository | Not built (blocks cutover) |
|---|---|---|
| Network | VPC template and policy checks (`infra/network.json`). Not deployed. | Everything runtime below |
| API | FastAPI app, routes, MCP at `/mcp` (Phases E and G) | Internal ALB, API Gateway with JWT authoriser, VPC Link, ECS service |
| Worker | `worker.py` job dispatcher; generation, enrichment, crawl jobs | ECS worker service, SQS queues and DLQ |
| Data | Alembic chain to `0036`; RLS and forced RLS; local PostgreSQL only | RDS instance, secrets rotation, backup policy |
| Identity | Local password login (`SPINE_ENV=local` only) and Cognito plan | Cognito user pool, tenant claims, user binding run |
| Objects | Local storage | S3 with tenant-prefixed keys and presigned URLs (plan only) |
| Frontend | Next static export, five routes | S3 and CloudFront hosting |
| Agents | Proposal and approval flow; LangGraph and LangChain dependencies | LangSmith (on hold); production agent runtime |
| Generation Lambda | Still in the reference code, not in the target | Retirement gate (section 6) |

Because most of the runtime is not built, this plan defines the gates and the order. It does
not describe a switch that can be run today.

## 2. Preconditions (all must hold before any step in section 4)

1. Full backend suite passes on the release commit (531 tests at the Phase I run).
2. Export parity passes (21 tests against the reference oracle, 14-column and 233-column).
3. Secret scan is clean on the release commit (pattern scan, Phase I; add a dedicated scanner
   before production sign-off).
4. Invariant tests INV-1 to INV-9 pass (`backend/tests/test_invariants.py` and related).
5. Frontend checks pass: typecheck, lint, format, build, `npm test`.
6. Phase H exit items are closed: browser check of the ported pages, role and tenant-switch
   frontend tests.
7. Open items in `docs/DECISIONS-LOG.md` that affect production are either closed or accepted
   in writing by the owner.

## 3. Migration areas

### 3.1 Identity (local to Cognito)

- Follows `docs/COGNITO-MIGRATION-PLAN.md`.
- Dry-run first: export the authorised roster without password hashes, then bind subjects.
- Tenant membership and roles stay in PostgreSQL. Cognito supplies identity only.
- Validation: each migrated user signs in through Cognito, gets the same role and tenant as
  before (INV-9), and the local login path is disabled in that environment.
- Rollback: re-enable local login only where `SPINE_ENV=local`. Production never had it.

### 3.2 Data (database)

- Schema: Alembic to the release head. Migrations `0035` and `0036` raise on downgrade, and
  the downgrade path of the earlier migrations was not reviewed in Phase I. Rollback is by
  restore from a snapshot, not by downgrade.
- Pre-cutover: take a snapshot and restore-test it into a separate instance.
- Copy: the target is a new database. Data moves from the reference database with a
  reviewed export and re-import, validated by row counts per table and the export parity tests
  run against the migrated data.
- Legacy tables are kept unchanged (`library_sources`, `spine_unpack_sessions`,
  `spine_library_bindings`, and the rest). New code writes only to the new tables.
- Reconciliation: per tenant, compare spine count, version count, row count per spine version,
  approval count and audit-event count between source and target. Any mismatch stops cutover.

### 3.3 Objects (files and source uploads)

- Planned layout: tenant-prefixed S3 keys, presigned URLs
  (`docs/PHASE-E-OBJECT-STORAGE-PLAN.md`). Object storage is not built yet.
- Copy with checksums. Reconcile object count and SHA-256 per tenant.
- Legacy object keys are preserved until the reconciliation passes.

## 4. Cutover steps (in order, each with a gate)

| Step | Action | Gate to continue |
|---|---|---|
| 0 | Approval to proceed, with named owner and rollback contact | Written approval |
| 1 | Create network from `infra/network.json` (reviewed template) | Policy checks and template validation pass |
| 2 | Create RDS single-AZ instance in the private data subnets, no public access | Connection from the app subnets only; backup enabled |
| 3 | Run Alembic to head against the new database | Migration succeeds; drift check passes |
| 4 | Migrate objects (3.3) and data (3.2) into the new environment | Reconciliation matches per tenant |
| 5 | Deploy API and worker images to ECS (same image, two services) | Health checks pass; worker consumes a test job |
| 6 | Bind Cognito users (3.1) | Sign-in and role checks pass for one user per role |
| 7 | Deploy frontend static export to S3 and CloudFront | Pages load; API calls succeed with the new identity |
| 8 | Run smoke tests: list, read, generate (worker), review, approval, export | All pass; export matches parity |
| 9 | Switch traffic (DNS or API Gateway route) | Error rate and latency within threshold for 60 minutes |
| 10 | Freeze the old environment as read-only; keep it for the rollback window | Owner sign-off |

Single instance only (INV-8). No multi-AZ failover, replicas or DR are part of this plan. RDS
Multi-AZ is not used.

## 5. Rollback

| Trigger | Action | Data handling |
|---|---|---|
| Failed gate in steps 1 to 8 | Stop. Leave traffic on the old environment. Destroy or quarantine new resources after owner approval. | No traffic moved, so no data to reconcile |
| Errors after step 9 | Switch traffic back to the old environment. | Writes made in the new environment since step 9 are listed and reconciled manually before any re-import |
| Identity failure | Re-enable the previous sign-in path for affected users. | Roles and tenant membership are not changed by rollback |
| Migration failure | Restore the database from the pre-cutover snapshot. Do not downgrade migrations `0035` and later. | Restore-tested snapshot only |

Rollback window: owner decides; the old environment stays read-only until then.

Reconciliation after rollback: compare the writes made during the window (audit events and
approvals are the source of truth) and replay approved changes only, with a human
sign-off for each batch.

## 6. Generation Lambda retirement gates

The reference generation Lambda retires only when all are true:

1. Worker-based generation passes the parity tests for the same inputs.
2. The worker has run in the target environment for an agreed period with no unexplained failures.
3. Queue DLQ is empty for the same period, or each DLQ item is resolved.
4. The old Lambda path is disabled in a test environment first, and rollback to it is tested.
5. Owner signs off. Retirement is a separate change, not part of the cutover.

## 7. Operational prerequisites (not yet in place)

- Secrets in AWS Secrets Manager, referenced by ARN only (INV-7).
- CloudWatch log groups and alarms for API, worker and DLQ.
- Backup and restore test schedule for RDS (no DR; restore-only).
- Client VPN access for operators, if required.
- Bedrock model access for the chosen region and model IDs.

## 8. Open questions for the owner

1. Which AWS account and region receive the first environment?
2. Who signs off each gate (named owner, rollback contact)?
3. Is data migration from the reference database in scope for the pilot, or does the pilot start empty?
4. LangSmith stays on hold. Confirm that production can run without tracing.
