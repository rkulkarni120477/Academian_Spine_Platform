# ADR-002: Shared-schema tenant isolation

- **Status:** Proposed for Checkpoint 2 approval
- **Date:** 2026-12-28
- **Decision owner:** Product owner, data owner and architecture

## Context

The reference application has no tenant enforcement, and its source library is explicitly application-wide. The new platform requires tenant isolation at request, database and agent-tool layers. The caller identified shared-schema `tenant_id` plus PostgreSQL Row-Level Security (RLS) as the default.

## Decision

Use one PostgreSQL database and shared schema. Add required tenant ownership to tenant records. Resolve and verify a user's tenant membership before beginning tenant work, then set transaction-local tenant context. Enforce ownership in service queries and forced RLS policies. Use composite tenant/entity foreign keys to prevent cross-tenant relationships. The API and worker database role must not own tenant tables or have `BYPASSRLS`.

Apply the same tenant boundary to background jobs, object-storage keys, audit context and LangGraph checkpoint reads/writes/resume. Global USMO/catalog reference data remains platform-owned and read-only to tenant application roles.

## Consequences

- One database deployment supports all tenants with a shared migration path.
- RLS is defense in depth, not a replacement for service authorization and query filters.
- Every transaction must initialize tenant context; missing context must deny access.
- The selected LangGraph PostgreSQL checkpointer must support a tenant-aware adapter or an equivalent guarded schema. Compatibility is a Phase 3 gate.
- The old test-schema `organization_id` mismatch must be resolved before migration design.

## Alternatives considered

- **Database/schema per tenant:** rejected for the initial single-instance product because it adds migration and operations overhead. Revisit only if a contractual isolation requirement makes shared-schema RLS insufficient.
- **Application filters without RLS:** rejected because one missed predicate could expose another tenant's records.

