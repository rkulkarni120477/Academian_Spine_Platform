-- Generation worker grants (migration 0009). The worker inserts new DRAFT versions and their rows,
-- writes audit events, and reads library sources. It never updates versions or rows, so approved
-- content stays immutable.
GRANT SELECT ON tenant_library_sources TO spine_worker;
GRANT INSERT ON spine_versions TO spine_worker;
GRANT INSERT ON spine_rows TO spine_worker;
GRANT INSERT ON audit_events TO spine_worker;
