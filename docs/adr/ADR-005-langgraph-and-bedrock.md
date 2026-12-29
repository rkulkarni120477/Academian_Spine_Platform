# ADR-005: Backend LangGraph orchestration with Bedrock inference

- **Status:** Accepted by user on 2026-12-28
- **Decision owner:** Product owner and architecture

## Context

The target uses LangChain/LangGraph, Amazon Bedrock, and PostgreSQL-persisted graph checkpoints. During Phase 2 the user explicitly selected backend/worker execution and removed AgentCore from the original requirement.

## Decision

Run a LangGraph supervisor and specialist graphs in the FastAPI backend's separate worker process. Persist durable job and graph checkpoint state in PostgreSQL, protected by the selected tenant boundary. Use Amazon Bedrock as the only model provider for agent and generation work, and configure model IDs per agent/environment. The single exception is the optional Ollama provider for the admin input generator, governed by ADR-009. Do not use AgentCore Runtime, AgentCore Memory or AgentCore Gateway.

The same graph package runs in the local Docker Compose environment. Agent tools call typed backend services and do not receive direct database credentials.

## Consequences

- The graph uses the application's tenant and authorization boundary rather than a separately deployed runtime.
- The worker and API share a deployable backend image and service layer.
- AgentCore is not part of this architecture or a future phase unless the user revises this decision.
- Model IDs, regions, SDK versions, invocation caps and evaluation thresholds remain unselected until access and quality/cost checks.
- Checkpointer compatibility with RLS is a Phase 3 implementation gate.

## Alternatives considered

- **AgentCore Runtime, Memory and Gateway:** rejected by the user's explicit Phase 2 decision.
- **Direct Bedrock calls without LangGraph:** rejected because the user requires LangGraph orchestration and persisted graph state.

