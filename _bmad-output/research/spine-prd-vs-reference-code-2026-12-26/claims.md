---
topic: Spine PRD vs reference code
sources: codebase,corpus
created: 2026-12-26T17:38
---

- (claim by lead) ref=[1] status=unverified kind=code — The 14-column national Spine export contract is defined by CANONICAL_EXPORT_FIELDS in backend/app/export/contract.py:29 (CANONICAL_EXPORT_FIELDS) @ 5d01a5b.
- (claim by lead) ref=[2] status=unverified kind=code — The CRE workbook is produced by build_workbook in backend/app/export/cre/builder.py:72 (build_workbook) @ 5d01a5b; the 233-column count is in the module docstring at line 11.
- (claim by lead) ref=[3] status=unverified kind=code — UserRole defines exactly CREATOR, SME_REVIEWER, ADMIN, VIEWER (backend/app/db/enums.py:12 (UserRole) @ 5d01a5b).
- (claim by lead) ref=[4] status=unverified kind=code — A STANDARDS_CROSSWALK job path exists with completion and failure audit (backend/app/crosswalk/jobs.py:54 (_audit_action) @ 5d01a5b).
- (claim by lead) ref=[5] status=unverified kind=code — Standards crosswalk enqueue is implemented (backend/app/crosswalk/jobs.py:240 (enqueue_standards_crosswalk) @ 5d01a5b).
- (claim by lead) ref=[6] status=unverified kind=code — Standards crosswalk jobs are claimed by the worker (backend/app/crosswalk/jobs.py:432 (claim_next_standards_job) @ 5d01a5b).
- (claim by lead) ref=[7] status=unverified kind=code — Spines carry a generation kind: legacy-v1 (14-column) or k12-usmo-v2 (backend/app/spine/models.py:67 (Spine) @ 5d01a5b).
- (claim by lead) ref=[8] status=unverified kind=code — The K12 generator module is 4,240 lines (backend/app/generation/k12.py).
- (claim by lead) ref=[9] status=unverified kind=code — Per-row clone is a route (backend/app/spine/router.py:721 (clone_row) @ 5d01a5b).
- (claim by lead) ref=[10] status=unverified kind=code — Subject delete is a route (backend/app/spine/router.py:767 (delete_subjects) @ 5d01a5b).
- (claim by lead) ref=[11] status=unverified kind=code — Validate is a route (backend/app/spine/router.py:790 (validate_version) @ 5d01a5b).
- (claim by lead) ref=[12] status=unverified kind=code — Submit-review is a route (backend/app/spine/router.py:818 (submit_review) @ 5d01a5b).
- (claim by lead) ref=[13] status=unverified kind=code — Publish is a route in the review module (backend/app/review/router.py:281 (publish_version) @ 5d01a5b).
- (claim by lead) ref=[14] status=unverified kind=code — MCP OAuth exposes /authorize (backend/mcp_server/server.py:113 (authorize_route) @ 5d01a5b) and /token (backend/mcp_server/server.py:117 (token_route) @ 5d01a5b).
- (claim by lead) ref=[15] status=unverified kind=text — The repo plan lists P8 as NOT STARTED (docs/cre_spine_analysis_51f51d46.plan.md:61).
- (claim by lead) ref=[16] status=unverified kind=text — The PRD states P8 is not built (docs/Spine-Platform-PRD.md, section 4 W6 and section 6.8 FR-AI-03).
- (claim by lead) ref=[17] status=unverified kind=text — No SSO or MFA identifiers appear in backend/app (word-boundary search for mfa, totp, sso, saml, oidc; no matches).
