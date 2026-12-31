# Phase 1 decisions (user answers, 2026-12-28)

Source questions: `docs/project-history/research-existing-spine-application-discovery/research-existing-spine-application-discovery.md`, section 4.

| # | Question | Decision | Effect on Phase 2 draft |
|---|---|---|---|
| 1 | Authorized user roster / password strategy | Acknowledged. Awaiting an authorized database or Cognito export. Password hashes will not be copied. | Still open; blocks Phase 3 auth migration. |
| 2 | Source library tenancy | Tenant-shared only. No tenant-private or cross-tenant catalog split. | Conflicts with AD-4 as drafted, which makes tenant sources private by default with curated global publishing. Phase 2 must be revised to remove the curated-global path for the library, or the user must confirm that curated global publishing stays. |
| 3a | Standards crosswalk (P8) | Keep. | Draft keeps it disabled until candidate data and acceptance criteria are approved. "Keep" is read as keep in scope; disabled-by-default still applies. Confirm. |
| 3b | OpenAI input generator | Keep. | **Conflicts with the mandatory Bedrock-only LLM requirement.** Needs an explicit decision: keep as an optional non-Bedrock provider (requires an ADR exception and dependency), or keep the feature on Bedrock only. |
| 4 | MCP writes and deletes need stored human approval | Yes. Every external-agent write or delete requires a stored human approval. | Matches AD-7. |
| 5 | Crawl SSRF guard | Yes. All crawling goes through one shared SSRF-safe guard. | Matches the draft's public-address rule. |
| 6 | Live AWS paths (EC2 worker, Lambda/SQS, remote crawler, Cognito) | None are live. All are to be built. | Parity requirement is functional, not infrastructure. The draft's single-instance envelope (AD-9) still applies. |
| 7 | Output profiles and legacy backfill | Keep `legacy-v1` and `k12-usmo-v2` as parity targets. Legacy backfill is intentionally excluded. | Confirm that "intentionally excluded" is the intended reading of "Yes". Add to the parity matrix as an explicit exclusion. |

## Confirmed (2026-12-28)

- MCP writes and deletes require stored human approval (item 4).
- All crawling goes through one shared SSRF-safe guard (item 5).
- `legacy-v1` and `k12-usmo-v2` are both parity targets (item 7, first part).
- No AWS paths are live; all are built new, and the single-instance limit applies (item 6).

## Answered (2026-12-28, second round)

- **OpenAI input generator → optional Ollama provider**, admin input generator only. The OpenAI option is dropped. Recorded as ADR-009 (Proposed; needs approval).
- **Library curated-global publishing → removed.** Sources and library records are tenant-shared only. ADR-004 and AD-4 are updated.
- **P8 standards crosswalk → in scope, disabled until candidate data is approved.**
- **Legacy backfill (P9) → in scope, not excluded.** This reverses the earlier reading. The PRD says P9 is "not started", and the reference dropped its backfill-jobs table. The scope is undefined, so it is added as `CAP-12` in the architecture with the scope marked pending.

## Third round (2026-12-28)

**Legacy backfill (P9) scope.** Defined from the reference code (`Existing Application/backend/app/spine/legacy_backfill.py`, `legacy_batch.py`, migration `b0c1d2e3f4a5`):

- Input: existing legacy-v1 Spine rows in each spine's current version, provided the version is editable and not empty.
- Matching: exact equality of `Exam_Objective_ID` or `Foundation_Standard_Ref` against `catalog_items.external_id`, on the ACTIVE version of catalogs the operator selects.
- Output: PROPOSED concepts and alignments with origin `LEGACY_BACKFILL`.
- Excludes: model calls, USMO resolution, approval, publication, and any invented ID or URI.
- Run: an operator terminal script over all eligible spines. The admin job table was dropped and is not carried forward.
- Tenancy: each run is scoped to one tenant.

**ADR-009.** Approved. Ollama is the optional non-Bedrock provider for the admin input generator only.

**User roster source.** Blocked; see open items.

## Open items

1. **User roster (blocker for Phase 3 auth):** A local PostgreSQL 19 install exists at `C:\Program Files\PostgreSQL\19`. Its server was running earlier today and was shut down at 12:43. It rejects the `postgres` login with password authentication, and no credentials were provided. Two ways forward: (a) start the server and provide a read-only export role or a dump, or (b) confirm the SQLite fallback. The roster must exclude password hashes.

1. **OpenAI input generator (3b):** keep as an optional provider, or Bedrock-only?
2. **Library tenancy (2):** confirm that curated global publishing of library sources is removed.
3. **P8 crosswalk (3a):** confirm "keep" means in scope but disabled until its data is approved.
4. **Legacy backfill (7):** confirm it is excluded from the new platform.
