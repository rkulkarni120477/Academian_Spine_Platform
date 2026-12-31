<!-- Last verified 2026-12-29: backend and frontend commands below run locally on Windows. -->

# Academian_Spine_Platform

Stride CRE / USMO Spine Platform: AI-assisted generation, SME review, and export of CTE Spines and CRE/USMO workbooks. Three layers: `spine-platform/frontend/` (React + Next.js, static export), `spine-platform/backend/` (Python FastAPI API and worker; agent frameworks LangChain and LangGraph; Amazon Bedrock as the AI provider), and PostgreSQL for the database (RDS in AWS; PostgreSQL 17 locally through Compose). Product requirements and invariants: `docs/Spine-Platform-PRD.md`.

## Policy

- Never edit anything under `Reference Code/`. It is read-only reference from the old Stride code.
- AI never approves or publishes content. Approval and publish are human actions only.
- AI never mints USMO, standard, catalog IDs, or URIs. Use only application-supplied candidates.
- Never change the 14-column national Spine schema.
- Never silently mutate APPROVED or PUBLISHED versions. Regeneration must not discard approved CRE mappings.
- Every route requires an explicit authorization dependency. Deny by default.
- Never commit secrets. AWS keys live in `.env` only. Commit `.env.example` with variable names and no values.
- Commit to `main` only. Do not create feature branches. Direct pushes to `main`; no required approvals.

## Where things are

- Product requirements, workflows, status lifecycle, and invariants: `docs/Spine-Platform-PRD.md`.
- Frontend (React + Next.js): `spine-platform/frontend/`.
- Backend (FastAPI API, worker, agent logic): `spine-platform/backend/`, Python package `src/spine_platform/`, migrations in `alembic/`.
- Compose, the network template and deployment notes: `spine-platform/docker-compose.yml`, `spine-platform/infra/`.
- Architecture and stack trade-offs: consult `docs/architecture/`. Record each decision in `docs/adr/`.
- Phase reports and deviations: `spine-platform/docs/` (`DECISIONS-LOG.md`, `PHASE-*-REPORT.md`).
- Local environment variables: `spine-platform/backend/.env` (not committed). Variable names are in `spine-platform/backend/.env.example`.
- `Existing Application/` (repo root) holds the pre-transformation backend, frontend and Database folders. It is gitignored and is not a target for new work.

## Running and verifying

Backend (run from `spine-platform/backend/`; Windows PowerShell, Python 3.11):
- Install: `python -m venv .venv`, then `.\.venv\Scripts\python.exe -m pip install -e . pytest ruff`. The `requirements.lock` file pins runtime packages only; pytest and ruff are installed separately.
- Run API: `.\.venv\Scripts\python.exe -m uvicorn spine_platform.main:app --host 127.0.0.1 --port 8000`. The API needs `SPINE_DATABASE_SECRET_ARN` and `SPINE_DB_CA_FILE` outside local mode.
- Run worker: `.\.venv\Scripts\python.exe -m spine_platform.worker`. It consumes the PostgreSQL job queue when `SPINE_WORKER_DB_SECRET_ARN` and `SPINE_DB_CA_FILE` are set, and otherwise only writes a heartbeat.
- Test: `.\.venv\Scripts\python.exe -m pytest -q`. Database tests start a disposable loopback PostgreSQL cluster. They need PostgreSQL binaries (set `SPINE_TEST_PG_BIN` if they are not on the default path).
- Lint and format: `.\.venv\Scripts\python.exe -m ruff check src tests alembic`, `.\.venv\Scripts\python.exe -m ruff format --check src tests alembic`. No type checker is configured yet.
- Migrations: `.\.venv\Scripts\python.exe -m alembic upgrade head`, with the migration secret configured for that one command only.

Frontend (run from `spine-platform/frontend/`):
- Install: `npm ci`
- Run: `npm run dev`
- Checks: `npm run lint`, `npm run typecheck`, `npm run format:check`, `npm test`, `npm run build`

Whole stack: run `docker compose up --build` from `spine-platform/`. Compose needs `SPINE_POSTGRES_PASSWORD_FILE` to point at an existing local secret file outside source control. The PostgreSQL password is read from that file and never placed in the environment or in source. Docker has not yet been verified in this environment.
- Before the first commit, make sure `.gitignore` excludes `.env`, local database files, `Reference Code/` and `Existing Application/`.
