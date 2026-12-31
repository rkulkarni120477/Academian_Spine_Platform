# Academian Spine Platform transformation

Phase A supplies the offline reference baseline. Phase B adds the API/idle worker,
static frontend, local Compose and network template. Phase C adds PostgreSQL
ownership, migrations, forced RLS and governed records. Phase D adds Cognito
access-token validation, tenant membership/RBAC, local session-family revocation
and an operator-only subject-binding interface. Business application integration
remains gated on later phases. See
[DECISIONS-LOG.md](docs/DECISIONS-LOG.md) and the [Phase B report](docs/PHASE-B-REPORT.md).
Phase C operations and database tests are documented in
[DATA-MODEL.md](docs/DATA-MODEL.md) and the [Phase C report](docs/PHASE-C-REPORT.md).
Identity configuration and deployment gates are in
[IDENTITY-AND-ACCESS.md](docs/IDENTITY-AND-ACCESS.md); authorized user onboarding is
described in [COGNITO-MIGRATION-PLAN.md](docs/COGNITO-MIGRATION-PLAN.md).
See the [Phase D report](docs/PHASE-D-REPORT.md) for the 186-test cumulative result
and remaining live-deployment gates.

From the repository root in PowerShell, using the existing Python 3.11 environment:

```powershell
.\backend\.venv\Scripts\python.exe -B -m pytest -c spine-platform/pytest.ini spine-platform/parity spine-platform/backend/tests spine-platform/infra/tests -q
```

For a fresh environment, install `backend/requirements.lock`,
`parity/requirements.txt` and `infra/requirements-test.txt` from this directory.
These pin target runtime and reference/Compose test dependencies. Runtime includes
SQLAlchemy, Alembic, psycopg, PyJWT/cryptography, httpx and the Secrets Manager SDK;
model, crawler and MCP
dependencies remain for their integration phases. PostgreSQL binaries are required
for C tests (`SPINE_TEST_PG_BIN` can select the directory). Tests use a separate
disposable loopback cluster, never an existing database.

The test command explicitly scopes collection to this target directory. Do not
run repository-wide pytest discovery across the read-only reference or existing
root application tests.

## Local application skeleton

From the repository root:

```powershell
$env:PYTHONPATH = (Resolve-Path spine-platform/backend/src).Path
.\backend\.venv\Scripts\python.exe -m uvicorn spine_platform.main:app --host 127.0.0.1 --port 8000
```

`GET /health` is liveness only. `GET /api/v1/me` and
`POST /api/v1/auth/logout` require configured Cognito authentication and an active
database membership. Missing configuration fails closed. Set `SPINE_ENV=production`
in deployed tasks to require configuration at startup. Other business routes,
readiness, documentation and MCP are not implemented. The worker can be run separately with the same interpreter
and `PYTHONPATH`, using `-m spine_platform.worker`. It emits a heartbeat, consumes
no jobs and exits on SIGTERM/SIGINT. Never treat the initialization-only local
PostgreSQL owner as an API/worker DB role.

From `spine-platform/frontend/`:

```powershell
npm ci --ignore-scripts
npm run lint
npm run typecheck
npm run build
npm test
npm run format:check
```

The build emits `out/` for static hosting. `npm test` checks that build artifact,
so build first. No secrets or tenant data are embedded in this shell. Next.js
static output can be served by a lightweight HTTP server or S3/CloudFront; see
the [static export guide](https://nextjs.org/docs/app/guides/static-exports).

## Local Compose

With an available Docker daemon, provide an existing local runtime secret file
outside source control, then run from the repository root:

```powershell
$env:SPINE_POSTGRES_PASSWORD_FILE = 'C:\secure\spine-postgres-password'
docker compose -f spine-platform/docker-compose.yml config --quiet
docker compose -f spine-platform/docker-compose.yml up --build
```

The path is illustrative, not a supplied file or password. Do not put the password
in `.env`, Compose YAML, an image or this repository. Production database settings
will use a Secrets Manager ARN; `.env.example` contains variable names with empty
values only. C defines and tests the non-owner roles, migrations and connection
boundary; API/worker business integration remains for later phases. This Compose
file remains a local skeleton: identity settings, database CA mounts and approved
JWKS egress must be integrated before authenticated container execution.
Compose currently publishes only `127.0.0.1:3000` (frontend) and
`127.0.0.1:8000` (API). The DB has no published port. All Compose networks are
internal; future AWS/model access requires explicit later-phase configuration.

There is exactly one Dockerfile per app; API and worker share the backend image.
Image builds and Compose startup were not verified because Docker's daemon was
unavailable. This phase validated Compose configuration and native app builds.

## Infrastructure

See [infra/README.md](infra/README.md) for network intent, allowed flows, required
ARNs and validation limits. There are no deployment scripts or AWS account calls.
The user chose to skip installing cfn-lint and cfn-guard. Project-specific policy
tests do not substitute for those validators or deployment/account-aware checks.

## Reference baseline

Only when deliberately establishing a new baseline:

```powershell
.\backend\.venv\Scripts\python.exe -B spine-platform/parity/refresh_goldens.py --write
```

Review fixture, reference-source and artifact changes together. Goldens contain
synthetic export outputs and reference HTTP/role contracts, including OpenAPI.
`manifest.json` fingerprints the reference Python/profile/template files, fixtures,
generated artifacts, reference commit and dependency versions. Ordinary tests
capture the reference in an isolated child process and compare to stored goldens.
The child strips app/credential environment variables, disables bytecode, rejects
dotenv reads and reference writes, and blocks network access. No application
lifespan or endpoint is executed. This is an accidental-side-effect guard, not an
OS security sandbox for untrusted Python.

The original XLSX artifacts are retained. Tests compare their stable logical and
structural content rather than ZIP timestamps. Phase A verifies reference baseline
repeatability. Target export/API/authorization parity is a later phase gate.

The CRE template includes 5,287 formatted rows. Snapshots retain populated rows
for review and record the full dimensions and a digest over every cell's value,
type and number format, including the trailing empty template rows.
