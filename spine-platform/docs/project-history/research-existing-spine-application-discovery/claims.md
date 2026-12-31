---
topic: Existing Spine application discovery
sources: '["codebase","corpus"]'
created: 2026-12-28T10:35
updated: '2026-12-28'
---

- (claim) ref=[1] status=verified kind=code — The application factory imports and mounts 15 REST routers; their source route decorators total 135, separate from three operational routes in main.py (backend/app/main.py:80 (create_app) @ 5d01a5b54ed8930022f04965188679d63a1101aa).
- (claim) ref=[2] status=verified kind=code — Four system RBAC roles are defined: CREATOR, SME_REVIEWER, ADMIN, and VIEWER (backend/app/db/enums.py:12 (UserRole) @ 5d01a5b54ed8930022f04965188679d63a1101aa).
- (claim) ref=[3] status=verified kind=code — Login uses Cognito when configured and local bcrypt verification otherwise (backend/app/auth/service.py:70 (authenticate_login) @ 5d01a5b54ed8930022f04965188679d63a1101aa).
- (claim) ref=[4] status=verified kind=code — The national Spine CSV header is defined as the fixed 14-column contract (backend/app/generation/constants.py:16 (CSV_HEADER) @ 5d01a5b54ed8930022f04965188679d63a1101aa).
- (claim) ref=[5] status=verified kind=code — SME approval and publication are separate service operations (backend/app/review/service.py:325 (approve) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/review/service.py:429 (publish) @ 5d01a5b54ed8930022f04965188679d63a1101aa).
- (claim) ref=[6] status=verified kind=code — The source-library implementation documents that there is no tenant table and library records are visible to any caller with source-read capability (backend/app/source_library/router.py:1 (Source Library HTTP API) @ 5d01a5b54ed8930022f04965188679d63a1101aa).
- (claim) ref=[7] status=verified kind=code — The user-supplied URL crawl path and the separate fetch helper are distinct code paths, and the crawl call path needs review for SSRF-safe public-address validation (backend/app/generation/source_pipeline.py:250 (_crawl4ai_text_local) @ 5d01a5b54ed8930022f04965188679d63a1101aa; backend/app/generation/k12.py:578 (_fetch) @ 5d01a5b54ed8930022f04965188679d63a1101aa).
- (claim) ref=[8] status=verified kind=code — A scan of all 924 tracked reference files found no high-confidence AWS access-key ID, AWS secret assignment, or private-key pattern; the deployment pipeline references AWS key variables without containing their values (azure-pipelines.yml:94 (DeployBackend env) @ 5d01a5b54ed8930022f04965188679d63a1101aa).
- (event) Checkpoint 1 discovery finalized: report citations anchored to the pinned reference commit; eight key claims verified; application code remains untouched; awaiting user review before Phase 2.
