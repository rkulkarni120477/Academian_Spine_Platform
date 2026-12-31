# ADR-007: Single-instance operational envelope

- **Status:** Accepted by user requirement on 2026-12-28
- **Decision owner:** Product owner

## Context

The user explicitly excludes disaster recovery and high availability. The user permits a single-instance deployment. Local development must run through Docker Compose.

## Decision

Design the initial deployment to run as a single instance. Local Compose includes frontend, API, worker and PostgreSQL; the worker reuses the backend image. Do not add multi-region deployment, replicas, failover, HA or automated backup/DR systems.

## Consequences

- The deployment remains operationally simple but has a single-instance availability boundary.
- The product owner must choose the hosting target, AWS region and data-retention policy before deployment.
- The architecture must not imply an availability or recovery objective that the user has not provided.

## Alternatives considered

- **Multi-region or active/passive infrastructure:** rejected as explicitly out of scope.
- **Horizontal scale in the initial topology:** deferred until workload evidence and a revised scope justify it.

