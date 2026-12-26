<!-- Verified 2026-12-26 against no commit: greenfield, repository not yet created. -->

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

- No install, run, test, or lint commands exist yet. Replace the TODO below with verified commands once the `frontend/` and `backend/` scaffolds exist.
- TODO: install, run, test, and lint commands for `frontend/` and `backend/`.
- Before the first commit, make sure `.gitignore` excludes `.env`, the SQLite database file, and `Reference Code/`.
