-- User references on the new library tables are composite with the tenant membership, as the
-- schema guard requires for every tenant relationship (migration 0012).
ALTER TABLE tenant_library_sources
  ADD CONSTRAINT fk_tenant_library_sources_created_by FOREIGN KEY (tenant_id, created_by)
  REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT;
ALTER TABLE spine_source_bindings
  ADD CONSTRAINT fk_spine_source_bindings_bound_by FOREIGN KEY (tenant_id, bound_by)
  REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT;
