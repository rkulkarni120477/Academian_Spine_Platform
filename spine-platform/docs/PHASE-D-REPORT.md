# Phase D — Identity and access

Date: 2026-12-31. Status: implementation complete and locally validated.
Phase E has not started. Live identity deployment and real user migration remain
separate gates.

## Changes

- Added `backend/src/spine_platform/auth/`: fixed-pool Cognito access-token
  verification with PyJWT RS256; bounded fixed-origin JWKS retrieval/cache and
  rotation; explicit deployment configuration; tenant-scoped verified-subject
  resolution; frozen capability catalogue and restricted custom-role resolution;
  reusable ownership, spine visibility and assigned-review policies.
- Integrated explicit route opt-in with the API's existing deny-by-default
  dependency. Added authenticated `/api/v1/me` and `/api/v1/auth/logout`.
  Unmarked future routes still deny even with a valid token. Errors retain the
  envelope, suppress internal details and prevent caching. Legacy password login,
  password change, cookie authentication and development identity bridges are absent.
- Added migration `0003_identity`, `db/identity.sql` and typed identity storage:
  opaque subject text and private global refresh-family revocation. Narrow
  API-only functions validate active tenant membership and logout actor context.
  No runtime user-credential grant, owner credential or broad identity role was
  introduced. Released Phase C revisions remain unchanged.
- Added an operator-only manifest validator/binding interface. It defaults to a
  dry run, requires the separate migrator login, checks existing active identities
  and expected memberships, refuses collisions/relinks/drift and applies an
  idempotent subject binding atomically. It never creates users or grants roles.
- Pinned PyJWT/crypto and httpx dependencies; 34 exact runtime pins have a verified
  dependency closure for Python 3.11 Windows/Linux marker environments. Updated
  blank environment names, package data and operation documentation.
- Added synthetic JWT, HTTP, resource-policy, real PostgreSQL authorization,
  revocation and onboarding tests; extended the disposable fixture with a
  separate synthetic migrator login.

## Validation

- Focused token/API skeleton suite: **56 passed**.
- Focused database identity/resource-policy suite: **27 passed**.
- Cumulative A–D suite: **186 passed in 551.89 seconds, zero skips**, including
  93 Phase D tests added to C's 93. Two dependency deprecation warnings concern
  Starlette/AnyIO's test portal alias and per-request test cookies; no test failed.
  PostgreSQL used only synthetic data in a separate disposable loopback cluster;
  cleanup completed with **zero remaining test-cluster directories**.
- Ruff lint and format: **passed, 37 Python files** across target backend, parity
  and infrastructure code.
- Frontend static artifact test: **1 passed**. No UI behavior changed in D.
- Backend wheel: **built**; inspected for auth modules, frozen capability JSON and
  identity migration SQL. The initial no-build-isolation attempt lacked the local
  `bdist_wheel` command; the pinned isolated setuptools build succeeded.

From the repository root, the cumulative command was:

```powershell
.\backend\.venv\Scripts\python.exe -B -m pytest -c spine-platform/pytest.ini spine-platform/parity spine-platform/backend/tests spine-platform/infra/tests -q -x --tb=short
```

The native PostgreSQL harness required unsandboxed execution for its Windows
restricted server token. It created/stopped only its marked disposable cluster
and removed only that cluster's directory. Existing databases were untouched.

## Design decisions and deviations

1. Access tokens are required; ID tokens cannot substitute for the signed tenant
   claim. JWT groups/roles do not grant capabilities. PostgreSQL membership is
   authoritative and refreshed on each request. The optional `aud` resource
   binding, when present, must match the configured API origin.
2. Legacy global user role remains backfill data, excluded from runtime SELECT
   grants. Opaque Cognito subjects are not forced into UUID syntax or 36 characters.
3. Local API logout requires an authenticated actor and revokes one refresh family
   across tenants. This intentionally differs from the legacy unconditional
   cookie-clearing logout. It does not claim Cognito provider logout or browser
   cookie removal; Phase H must complete those integrations.
4. The local password-login and password-change routes are intentionally removed;
   the reference `/me` response fields are preserved, with tenant membership role.
   Full application routing/resource integration remains E.
5. The 30-capability and custom-role rules retain reference semantics. Resource
   helpers do not alter frozen-version guards, grant approval or publish content.
6. Real migration is replaced here by a tested operator interface and documented
   runbook because no authorized roster/pool was supplied. The tool was exercised
   only on synthetic identities in disposable databases; no invitation was sent.

## Deployment gates and limits

- No AWS calls/resources/deployments, real database migrations, user migrations,
  commits or pushes occurred. Reference application and source architecture/ADR
  files were not edited by Phase D.
- The live pool/client, resource-server scope, trusted access-token tenant-claim
  provisioning and refresh-family behavior must be configured and tested before
  deployment. Claim customization may require a supported Cognito feature/trigger
  setup; none was silently provisioned.
- Phase B API egress stays closed. The identity runbook specifies the fixed JWKS
  destination and a reviewed destination-filtered egress design. Network/proxy
  implementation and live key rotation tests remain deployment prerequisites.
  No unrestricted API public-egress rule was added.
- No real Cognito login, refresh, managed logout, DNS, TLS front door, API Gateway
  authorizer, Secrets Manager read or RDS connection was validated. Stubbed public
  keys and synthetic identities do not establish live integration readiness.
- PostgreSQL tests use disposable loopback **PostgreSQL 19.0**; PG17/RDS and Docker
  image/runtime execution remain unverified. Docker daemon is unavailable.
  Missing cfn-lint/cfn-guard remain skipped per the user's earlier instruction;
  no CloudFormation templates changed in D.
- Offline JWT verification alone does not observe remote administrative revocation
  immediately. Local session-family revocation and application deactivation are
  enforced. Retain fingerprints for the maximum refresh-family lifetime before
  an approved cleanup process; no premature expiration or token storage.
- General new-user/membership administration, all business routes, browser
  code/PKCE login, and the human-action/agent workflow remain E/H/F work as planned.

See [identity design](IDENTITY-AND-ACCESS.md),
[Cognito migration plan](COGNITO-MIGRATION-PLAN.md),
[decision log](DECISIONS-LOG.md) and the consolidated
[Phases.md](../../docs/Phases.md).

No code-blocking questions remain. Real onboarding and deployment need their
separate configuration, roster and authorization gates. Wait for explicit
go-ahead before Phase E.
