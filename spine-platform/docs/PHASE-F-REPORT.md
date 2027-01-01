# Phase F report: agent platform

**Status: closed, with one exit item deferred by user decision (LangSmith).**

## What is built
- **Checkpoints.** `agents/checkpoints.py` implements a tenant-aware LangGraph saver on the application's own tables (`agent_checkpoints`, `agent_checkpoint_writes`). Both tables use FORCE RLS and are append-only. The worker can read and insert, but not update or delete. No provider-created checkpoint tables are used. Migrations 0023 and 0024.
- **Alignment specialist.** `agents/alignment.py`. Proposes ALIGN_CATALOGUE using candidate IDs only. Its two tools cannot approve, commit, publish or mint.
- **Specialists and supervisor.** `agents/specialists.py` and `agents/task_supervisor.py`. Tasks: `alignment`, `usmo`, `review`, `evidence`. Review and evidence are read-only. USMO proposes NORMALIZE_USMO using candidate entries only. Migration 0026.
- **Approved alignment apply.** `agents/alignment_apply.py` and `agents/apply.py`. A human apply finalises an approved proposal as an APPROVED alignment. Migration 0025 guards the insert. The applying human is recorded as creator and decider.
- **Governance.** `commit_approved` takes an optional `actor_id` so trigger checks see the applying human.

## Exit evidence
| Requirement | Evidence |
|---|---|
| An agent cannot commit without a valid human approval | `tests/test_alignment_apply.py` (approval required; direct APPROVED insert refused outside an apply; mismatched insert refused inside one; worker has no alignment write) and `tests/test_agent_platform.py` |
| Changed, stale, reused or cross-tenant approvals fail | `APPROVAL_MISMATCH` on an altered change; `ALREADY_EXECUTED` on reuse; 404 across tenants (`tests/test_agent_platform.py`, `tests/test_alignment_apply.py`) |
| Candidate-only identifiers | Invented and cross-tenant IDs are dropped (`tests/test_agent_platform.py`, `tests/test_specialists.py`) |
| Tenant-safe checkpoint resume | A thread resumes only in its own tenant (`tests/test_agent_platform.py`, `tests/test_specialists.py`) |
| No approve, commit, publish or mint tools | `TOOL_NAMES` checks in the agent tests |
| Fail-closed provider | `UnconfiguredProvider` refuses; no proposal is written |

## Deferred (recorded, not done)
- **Self-hosted LangSmith with redaction.** On hold by user decision. Phase G and later do not depend on it. It must be validated against the single-instance envelope before it is built.

## Not built in this phase (recorded in DECISIONS-LOG)
- Applying an approved NORMALIZE_USMO change. The USMO registry is append-only, so this needs a design.
- Generation as a supervisor node. Generation already runs as the worker's GENERATE_SPINE job.

## Test results
Full backend suite at the end of Phase F: 457 passed, 0 failed.
