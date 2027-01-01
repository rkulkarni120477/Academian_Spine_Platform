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

## Phase H status

Phase H is closed with one exception: tenant switching is not browser-verified (see
`docs/PHASE-H-REPORT.md`). The browser check of login, roles, lists and sign-out passed.

## Status

Phase I deliverables are complete: regression, parity, secret scan, invariant tests, and the
cutover plan. Cutover precondition 6 (Phase H exit, including tenant switching) is met except
for the tenant-switch browser check, recorded as an exception in `docs/PHASE-H-REPORT.md`.
Running the cutover still needs the runtime services (section 1 of the cutover plan) and
separate approval.

## Deviations

Unchanged in Phase I. Each is recorded in `docs/DECISIONS-LOG.md`.
