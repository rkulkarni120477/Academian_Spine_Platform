-- Approved K-12 writes through MCP (migration 0035). The approver role may write the K-12 JSON
-- columns on rows inside an approved MCP_WRITE apply. The row guard (0033) limits which rows.
GRANT UPDATE (k12_fields, certificates, usmo_objectives) ON spine_rows TO spine_human_approver;
GRANT INSERT (k12_fields, certificates, usmo_objectives) ON spine_rows TO spine_human_approver;
