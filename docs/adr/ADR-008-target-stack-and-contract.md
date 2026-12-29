# ADR-008: Target stack and fixed Spine contract

- **Status:** Accepted by user requirement on 2026-12-28
- **Decision owner:** Product owner and architecture

## Context

The requested target stack is Next.js App Router/TypeScript, Python/FastAPI, LangChain/LangGraph, SQLAlchemy 2.x, Alembic, PostgreSQL, Amazon Bedrock and Docker. The national Spine CSV schema is a fixed 14-column contract. The user later explicitly removed AgentCore.

## Decision

Use the specified frontend/backend/database stack, with a Dockerfile per frontend and backend and a root Docker Compose file for local development. Preserve the national 14-column contract and golden prompt behavior. Use Bedrock only for model inference, with configurable per-agent model IDs, except the optional Ollama provider for the admin input generator approved in ADR-009. Do not use AgentCore. Select and lock compatible dependency versions during Phase 3 validation rather than pinning unverified versions in the architecture.

## Consequences

- Existing Spine domain behavior is adapted to the new framework rather than copied as an independent application.
- The 14-column national export remains separate from the profile-driven CRE workbook.
- Version compatibility, selected model/region and account access require implementation-time validation.
- Static AWS credentials used for local development belong only in ignored `backend/.env`; production should use workload IAM roles where available.

## Alternatives considered

- **Change the required stack:** rejected because the user specified it.
- **Widen the national schema to include CRE fields:** rejected because the export contract is a hard invariant.
- **Pin versions or model IDs now:** deferred because no compatibility test or deployment region has been selected.

