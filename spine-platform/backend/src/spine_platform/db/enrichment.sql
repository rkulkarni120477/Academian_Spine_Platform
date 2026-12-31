-- Enrichment worker grants (migration 0020). The worker reads the target version, its rows and
-- the bound catalogue, then records proposals through agents/governance. It has no UPDATE on
-- spine rows or versions, so approved and published content stays immutable.
GRANT SELECT ON spine_versions, spine_rows, tenant_catalog_versions, tenant_catalog_items
  TO spine_worker;
