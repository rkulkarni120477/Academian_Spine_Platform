-- Read grants for the specialist agents (migration 0026). Every read runs in the tenant session.
-- None of these grants allows a write; proposals are still the only agent output.
GRANT SELECT ON usmo_entries, spine_version_evidence, evidence TO spine_worker;
