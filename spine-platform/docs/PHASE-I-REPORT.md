# Phase I report: hardening and cutover plan

## Results

| Check | Result |
|---|---|
| Backend full suite (`backend/tests`) | 531 passed, 0 failed, exit 0 |
| Export parity (`parity/`, reference oracle) | 21 passed |
| Invariant tests | Included in the full suite (`test_invariants.py`) |
| Secret scan (pattern scan, 428 tracked and new files) | No matches. `.env`, `.localdb/` and `frontend/out/` are git-ignored |
| Frontend typecheck, lint, format, build, `npm test` | Pass (Phase H slice 1) |

The secret scan is a pattern scan, not a dedicated scanner. Run gitleaks or an equivalent
before production sign-off.

## Files added in Phase I

- `docs/CUTOVER-PLAN.md`: preconditions, migration areas, ordered cutover gates, rollback,
  Lambda retirement gates, operational prerequisites, open questions. Not executed.
- `docs/PHASE-I-REPORT.md`: this report.

## Not closed

Phase I exit depends on Phase H exit items that are still open: a browser check of the
ported pages, and role and tenant-switch frontend tests. Until those are done, Phase H is not
closed, and the cutover plan's precondition 6 is not met.

Other open items are in `docs/DECISIONS-LOG.md` and in section 1 of the cutover plan. The
runtime services (ALB, API Gateway, ECS, RDS, Cognito, S3, CloudFront, SQS) are not built, so
the cutover cannot be run yet.

## Deviations

Unchanged in Phase I. Each is recorded in `docs/DECISIONS-LOG.md`.
