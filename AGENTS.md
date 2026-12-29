<!-- Last verified 2026-12-29: backend and frontend commands below run locally on Windows. -->

# Academian_Spine_Platform

Stride CRE / USMO Spine Platform: AI-assisted generation, SME review, and export of CTE Spines and CRE/USMO workbooks. Three layers: `frontend/` (React + Next.js), `backend/` (Python FastAPI, agent frameworks LangChain, LangGraph, LangSmith, AWS as AI provider), and SQLite for the database. Product requirements and invariants: `docs/Spine-Platform-PRD.md`.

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
- Frontend (React + Next.js): `frontend/`, to be created.
- Backend (FastAPI, agent logic): `backend/`, to be created.
- Architecture and stack trade-offs: consult Winston (`bmad-agent-architect`). Record each decision in `docs/adr/` once that folder exists.
- Local environment variables: see `.env.example`, to be created.

## Running and verifying

Backend (run from `backend/`; Windows PowerShell, Python 3.11):
- Install: `python -m venv .venv` then `.\.venv\Scripts\python.exe -m pip install -e ".[dev]"`
- Run API: `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`
- Run worker: `.\.venv\Scripts\python.exe -m app.workers.generation_worker --tenant-slug <slug>`
- Test: `.\.venv\Scripts\python.exe -m pytest tests -q`. Database tests skip unless `ACADEMIAN_TEST_DATABASE_URL` and `ACADEMIAN_TEST_OWNER_URL` are set.
- Lint and types: `.\.venv\Scripts\python.exe -m ruff check app tests alembic`, `.\.venv\Scripts\python.exe -m ruff format --check app tests alembic`, `.\.venv\Scripts\python.exe -m mypy app`
- Migrations: `.\.venv\Scripts\python.exe -m alembic upgrade head` with `MIGRATION_DATABASE_URL` set for that one command only.

Frontend (run from `frontend/`):
- Install: `npm ci`
- Run: `npm run dev`
- Checks: `npm run lint`, `npm run typecheck`, `npm run format:check`, `npm test`, `npm run build`

Whole stack: `docker compose up --build` from the repo root. Compose reads `backend/.env` at run time and needs `POSTGRES_PASSWORD`, `API_DATABASE_URL` and `WORKER_TENANT_SLUG` set in the shell.
- Before the first commit, make sure `.gitignore` excludes `.env`, the SQLite database file, and `Reference Code/`.
