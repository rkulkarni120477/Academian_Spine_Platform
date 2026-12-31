# ADR-003: Tenant context and membership-scoped RBAC

- **Status:** Proposed for Checkpoint 2 approval
- **Date:** 2026-12-28
- **Decision owner:** Product owner and identity administrator

## Context

The reference defines `CREATOR`, `SME_REVIEWER`, `ADMIN` and `VIEWER`, plus restricted custom-role subsets. The new platform must preserve those meanings and resolve tenant context on every request. The user selected browser subdomains and a tenant header for API/MCP calls.

## Decision

Keep one global user identity and represent tenant participation with `TenantMembership`. Store the existing system role or permitted custom-role assignment on that membership. A user may join multiple tenants, but each request selects exactly one tenant.

Resolve browser tenant from an allow-listed host/subdomain and API/MCP tenant from an explicit header. If both are supplied, reject a mismatch. Treat both as selectors only: authenticate first, verify active membership and capability, then establish the transaction-local RLS context. Keep tenant `ADMIN` scoped to its tenant. Global reference-data import uses a separate operations identity that cannot read tenant business records.

## Consequences

- Existing role capability semantics can be preserved without making roles global across tenants.
- Users with multiple memberships must select an active tenant for each request.
- Trusted proxy/host allow-lists and MCP tenant-selection semantics must be defined before external exposure.
- An authorized production roster and Cognito export are still required to map real users and memberships.

## Alternatives considered

- **Trust a tenant header or subdomain by itself:** rejected; request-controlled values do not prove membership.
- **Keep roles global on the user record:** rejected because one global role would have ambiguous privileges across multiple tenant memberships.

