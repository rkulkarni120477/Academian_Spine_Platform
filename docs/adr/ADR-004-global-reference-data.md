# ADR-004: Global reference data and tenant-private sources

- **Status:** Accepted by user on 2026-12-28
- **Decision owner:** Product owner

## Context

The user selected global authoritative USMO/catalog data and tenant-private source-library data. Because registry/catalog records affect all tenants, tenant administration must not mutate shared authority records.

## Decision

Store authoritative USMO registry and catalog data as platform-owned reference records. Tenant application roles may read eligible candidates but cannot update or delete them. Only a trusted operations import process may load or correct global reference data. Store user-provided source and library records within their owning tenant only. Do not publish tenant sources or library records globally; there is no curation path to global data (user decision, 2026-12-28).

## Consequences

- Candidate IDs remain application-supplied and globally authoritative.
- Tenant users cannot change reference data used by other tenants.
- Operations import must be auditable and must not have access to tenant business data.
- Global data sources, licensing, file formats and import cadence remain prerequisites for production loading.

## Alternatives considered

- **Allow every tenant administrator to edit shared records:** rejected because one tenant could change data consumed by every tenant.
- **Share every source-library record globally:** rejected because user-uploaded material is private unless explicitly curated.

