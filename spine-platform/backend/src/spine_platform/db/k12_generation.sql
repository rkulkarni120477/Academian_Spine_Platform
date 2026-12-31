-- K-12 generation worker grants (migration 0019). The worker reads the tenant's active K-12
-- subject list to flag subjects missing from the taxonomy. Spine rows and versions are written
-- through the grants already given by migrations 0009 and 0011: INSERT only, no UPDATE on rows.
GRANT SELECT ON tenant_taxonomy_nodes TO spine_worker;
