-- Row inserts check their version with SELECT ... FOR SHARE, which needs UPDATE privilege on the
-- table. The worker is given UPDATE on one harmless column only. protect_version() still blocks
-- any change to APPROVED or PUBLISHED versions, so approved content stays immutable (migration 0011).
GRANT UPDATE (change_summary) ON spine_versions TO spine_worker;
