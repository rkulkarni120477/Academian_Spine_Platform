# Phase G report: MCP server

Status: closed. Exit criteria from `docs/Phases.md`: tool-contract parity, authorization and
cross-tenant read/write rejection, approval checks, and revision-conflict tests for all tools.

## Tool contract
All 12 reference tools are registered at `/mcp/` (mounted on the API), with the reference names:
get_spine, list_subjects, find_rows, get_rows, start_unpack_session, get_next_batch, commit_batch,
get_session_progress, abort_session, update_rows, replace_selected_rows, delete_subjects.

## Writes
Every row write is a proposal (`MCP_WRITE`). Nothing changes until a human approves the exact change.
The approver role applies it, and the database guards limit which rows it may touch
(migrations 0028-0035). Self-approval is refused (four-eyes).

## Evidence
- Full backend suite on the final code: 520 passed, 0 failed (includes the invariant tests).
- Parity suite against the reference: 21 passed, 0 failed.
- Secret scan over 328 tracked and new files: no AWS keys, bearer tokens, private keys or
  hard-coded passwords. Ignored secret files confirmed ignored.
- MCP tests: reads (9), unpack (10), update_rows (16), delete_subjects (10),
  replace_selected_rows and commit_batch (15), K-12 fields (5).

## Deviations and exceptions (details in DECISIONS-LOG.md)
- Approval is required for all MCP writes (reference writes after chat confirmation).
- Four-eyes: the requester cannot approve their own write.
- Per-row audit is replaced by one audit event per approved apply, with counts and IDs.
- `SUBJECT_NOT_FOUND` does not list the available subjects (error type has no details field).
- The reference's enrichment-running check is not ported.
- The target REST path still does not write K-12 fields (MCP does).
- Legacy `spine_unpack_sessions` is kept as is; the new cursor table is `tenant_unpack_sessions`.

## Open items carried forward
- Enrichment-running check (not ported).
- REST write path for K-12 fields (not in Phase G scope).
