# ADR-001: Modular monolith

- **Status:** Proposed for Checkpoint 2 approval
- **Date:** 2026-12-28
- **Decision owner:** Product owner and architecture

## Context

The platform contains coupled authoring, generation, review, registry, catalog and export capabilities. It is a new application with no evidence that independent service deployments are required. The local target includes a frontend, FastAPI backend and PostgreSQL; asynchronous generation requires a worker.

## Decision

Use a modular monolith. FastAPI and a separate backend worker process share one backend package, domain service layer and PostgreSQL system of record. Build both processes from the same backend Docker image. Keep the Next.js frontend as a separate application.

## Consequences

- Domain rules and authorization remain centralized in backend services.
- Long-running generation does not occupy an HTTP request worker.
- The API and worker can scale independently later without splitting domain ownership.
- Modules must not read or mutate another domain's tables outside its service/repository boundary.
- Microservices and an external message broker are not part of the initial architecture.

## Alternatives considered

- **Separate services per domain:** rejected because it duplicates authorization and transaction boundaries without a demonstrated deployment need.
- **Run jobs inside API requests:** rejected because generation and enrichment can outlive request timeouts and require durable retry.

