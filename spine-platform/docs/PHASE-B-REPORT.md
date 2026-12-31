# Phase B: repository and infrastructure skeleton

Status: skeleton implemented; final validation results recorded below. Phase C
has not started. The user explicitly approved reduced validation and skipped
installation of the missing CloudFormation validators.

## Changed files

All changes are under `spine-platform/`:

- `backend/pyproject.toml`, `backend/requirements.lock`, `backend/Dockerfile`,
  `backend/.dockerignore`.
- `backend/src/spine_platform/__init__.py`, `main.py`, `worker.py` and
  `backend/tests/test_skeleton.py`.
- `frontend/package.json`, `package-lock.json`, `tsconfig.json`, `next.config.ts`,
  `next-env.d.ts`, `eslint.config.mjs`, `.prettierignore`, `.dockerignore`,
  `Dockerfile`, `nginx.conf`, `app/layout.tsx`, `app/page.tsx`, `app/globals.css`,
  `tests/static-hosting.test.mjs`.
- `infra/render_network.py`, `infra/network.json`, `infra/policy.py`, `infra/requirements-test.txt`,
  `infra/tests/test_network.py`, `infra/README.md`.
- Root `docker-compose.yml`, `.env.example`, `.gitignore`, `pytest.ini`, `README.md`;
  `docs/DECISIONS-LOG.md` and this report.

API and worker share one backend image. The API registers only explicit public
liveness; any newly registered business route denies access until identity is
implemented. Errors use the reference's `error.code`/`error.message` envelope.
The worker emits an idle heartbeat and consumes no jobs. Next.js exports a static
application shell served by an unprivileged Nginx container, compatible with the
later S3/CloudFront hosting target. There are no pretend business endpoints.

Compose defines frontend, API, worker and PostgreSQL with isolated networks. Only
localhost frontend/API ports are published; PostgreSQL is not published. The
database password is supplied through a runtime Docker secret file, never a
password value in config. API/worker do not receive the local DB owner credential.

## Validation

- Python full-suite result: **43 passed in 58.70 seconds**, including all Phase A parity tests; one upstream Starlette/AnyIO deprecation warning.
- New backend/infrastructure tests: **22 passed**.
- Frontend production build and static artifact test: **passed, 1 test**.
- Frontend lint/typecheck/format: **passed**.
- Backend package wheel build: **passed**, pure Python wheel produced using the pinned build backend.
- Ruff lint/format checks: **passed**, all 13 Python files.
- Compose configuration: **passed** with a validation-only secret-file path.
- Project network policy: **0 findings**, including negative mutation tests.
- cfn-lint schema validation: **not run**, missing tool; user explicitly skipped.
- cfn-guard security/compliance: **not run**, missing tool; user explicitly skipped.
- AWS account-aware validation/deployment: **not run; no AWS resources created**.
- Docker image builds, Nginx runtime and Compose startup: **not run**, Docker daemon
  is unavailable. Native app builds/tests and Compose parsing do not prove image
  build/startup success.

The full Python suite was run from the repository root with explicit scope:

```powershell
.\backend\.venv\Scripts\python.exe -B -m pytest -c spine-platform/pytest.ini spine-platform/parity spine-platform/backend/tests spine-platform/infra/tests -q
```

The full repository/image/config secret scan remains Phase I. Docker contexts use
allow-lists and exclude environment files, caches and existing application trees.
No production secrets or AWS credentials were introduced. Package compatibility
was checked in the existing local Python 3.11 and Node 24 environments; base image
digests and live AWS-region compatibility are not yet locked/verified.

## Deviations and remaining gates

- PostgreSQL replaces SQS; crawler runs in the backend-image worker. No SQS or
  Lambda resource/endpoint is included.
- Two-AZ subnets exist for managed-service prerequisites, while all future app
  tasks and the DB remain in one AZ. Exactly one NAT and one VPN association.
  No replicas, failover, autoscaling or DR were added.
- Network foundations are templated; the ALB, API Gateway/VPC Link, ECS services,
  actual DB and static hosting resources are future provisioning work.
- Local PostgreSQL owner is initialization-only. Non-owner tenant runtime roles,
  migrations, RLS and actual DB connectivity belong to Phase C.
- Operator VPN uses existing ACM mutual-TLS certificate references; tenant/user
  identity remains the separately chosen Cognito pool. Certificate lifecycle and
  approved operator access require operational configuration before deployment.
- API public egress for Cognito JWKS remains an explicit D/E networking decision.
  Worker public HTTPS does not replace mandatory crawler SSRF checks.
- Generated network template exceeds the inline CloudFormation body limit; use
  an approved S3 template URL or split it before a future authorized deployment.

Reference code, existing root applications, ADRs and architecture document were
not changed. No commit, push, deployment or AWS resource creation occurred.

## Next gate and proposed source-document changes

Await user review and go-ahead before Phase C. The requested architecture/ADR
updates remain proposals in [DECISIONS-LOG.md](DECISIONS-LOG.md), not edits to those
source documents. Add managed-service two-AZ subnet prerequisites, operator VPN
certificate prerequisites and the explicit PostgreSQL queue/crawler overrides
when the source documents are separately authorized for revision.
