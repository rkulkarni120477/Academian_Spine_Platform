---
title: Spine Platform PRD vs reference code
topic: Completeness and accuracy of docs/Spine-Platform-PRD.md against the reference code
ask: Are the necessary requirements captured from the old reference code?
created: 2026-12-26
updated: 2026-12-26
validation: normal
status: draft
sources: ["codebase", "corpus"]
repository: Reference Code/stride-cre-spine-builder
branch: main
commit: 5d01a5b54ed8930022f04965188679d63a1101aa
claims:
  unverified: 17
---

# Spine Platform PRD vs reference code

**Method:** Codebase track on the pinned commit `5d01a5b`, plus the reference repo's own `docs/` as corpus evidence. The reference repo is read-only and was not modified. Verification was inline by the lead, not by independent fresh-context verifiers. Code citations passed the mechanical `anchors` check at the pinned commit. Claims stay `unverified` in `claims.md` until an independent verifier runs (see Open questions).

## Answer

**Partly.** The PRD captures the core product: the 14-column national export, CRE export, the four roles, the spine status lifecycle, the USMO registry, catalogs and alignments, the MCP surface, and most of the security and operations gaps. It is **not complete**, and it contains one claim the code contradicts directly.

## 1. Contradicted by the code

- **P8, the AI standards crosswalk, is implemented, not pending.** The PRD says it is not built (PRD sections 4 W6 and 6.8 FR-AI-03). The code has a `STANDARDS_CROSSWALK` job type with a completion and failure audit path (`backend/app/crosswalk/jobs.py:54 (_audit_action) @ 5d01a5b`), an enqueue method (`backend/app/crosswalk/jobs.py:240 (enqueue_standards_crosswalk) @ 5d01a5b`), and a worker claim method (`backend/app/crosswalk/jobs.py:432 (claim_next_standards_job) @ 5d01a5b`). It also has a SHA-pinned prompt asset and Bedrock as the provider (`backend/app/crosswalk/standards_constants.py`). The repo plan agrees with the PRD: it lists P8 as "NOT STARTED" in `docs/cre_spine_analysis_51f51d46.plan.md:61`. Either the plan is stale or the code is partial. Whether the P8 implementation is complete or tested is **not verified** here.

## 2. Present in code, absent or underspecified in the PRD

- **K12 spine variant.** Spines carry a generation kind: `legacy-v1` (14-column) or `k12-usmo-v2` (`backend/app/spine/models.py:67 (Spine) @ 5d01a5b`). The K12 generator is a 4,240-line module (`backend/app/generation/k12.py`). The PRD mentions K12 only as a time budget in NFR-PERF-01 and as a file-size note in F-09. It has no requirements for this variant.
- **Standards crosswalk and USMO-normalize job endpoints.** Besides the enqueue call, the code has a USMO-normalize enqueue route (`backend/app/crosswalk/jobs_router.py:178 (enqueue_usmo_normalize) @ 5d01a5b`) and crosswalk-catalog and latest-job routes. PRD W5 covers only the concept proposal.
- **Spine version workflow steps.** Row clone, subject delete, validate, and submit-review are separate routes: `backend/app/spine/router.py:721 (clone_row) @ 5d01a5b`, `:767 (delete_subjects) @ 5d01a5b`, `:790 (validate_version) @ 5d01a5b`, and `:818 (submit_review) @ 5d01a5b`. PRD W2 goes straight from generation to SME assignment and never mentions validate or submit-review.
- **Publish is a review-router action.** Publish is `backend/app/review/router.py:281 (publish_version) @ 5d01a5b`. The PRD's FR-REV-03 covers the behavior but not where it lives. This is a documentation point, not a gap.

## 3. Verified as captured

- **14-column national contract** is defined in `backend/app/export/contract.py:29 (CANONICAL_EXPORT_FIELDS) @ 5d01a5b`. PRD FR-SPN-07 and section 8 match.
- **233-column CRE workbook.** The column count is stated in the module docstring of `backend/app/export/cre/builder.py:11`. The workbook is produced by `backend/app/export/cre/builder.py:72 (build_workbook) @ 5d01a5b`. PRD FR-EXP-03 matches.
- **Four roles** (`CREATOR`, `SME_REVIEWER`, `ADMIN`, `VIEWER`) are defined in `backend/app/db/enums.py:12 (UserRole) @ 5d01a5b`. PRD section 3 matches.
- **MCP OAuth endpoints** exist: `/authorize` at `backend/mcp_server/server.py:113 (authorize_route) @ 5d01a5b` and `/token` at `backend/mcp_server/server.py:117 (token_route) @ 5d01a5b`. PRD FR-MCP-01 matches.
- **No SSO or MFA code.** A word-boundary search of `backend/app` for `mfa`, `totp`, `sso`, `saml`, and `oidc` found no matches. PRD FR-AUTH-05 correctly lists this as a gap. Search-based, not line-cited.

## 4. Not verified in this run

- The PRD's security and operations gaps (F-01 to F-10) and the NFR status table were **not re-checked** against code. They are taken from the PRD as written.
- The MCP tool list (seven tools in W9) and the route count discrepancy in PRD section 11 were not counted.
- The P8 implementation's completeness, tests, and whether it is wired to the UI.

## Open questions

1. Is P8 complete? The code has the full path, but the plan says not started. Someone with repo history should decide which is current.
2. Is the K12 spine variant in scope for the new three-layer build, or is it legacy to be dropped?
3. Were fresh-context verifiers skipped? Yes: the lead ran this inline, so there was no independent verification of claims. Re-run the verifier step before relying on the counts.
