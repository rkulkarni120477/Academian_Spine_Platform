-- Approved subject deletes renumber kept rows (migration 0032). Only row_order is writable here.
GRANT UPDATE (row_order) ON spine_rows TO spine_human_approver;
