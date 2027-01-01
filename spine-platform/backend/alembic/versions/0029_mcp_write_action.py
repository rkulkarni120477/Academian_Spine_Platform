"""Allow the MCP_WRITE proposal action (Phase G). Extends the action check from migration 0002."""

from alembic import op

revision = "0029_mcp_write_action"
down_revision = "0028_mcp_write_apply"


def upgrade():
    op.execute("ALTER TABLE action_proposals DROP CONSTRAINT ck_proposal_action")
    op.execute(
        "ALTER TABLE action_proposals ADD CONSTRAINT ck_proposal_action CHECK (action IN "
        "('GENERATE_VERSION','UPDATE_ROWS','DELETE_SOURCE','ALIGN_CATALOGUE','NORMALIZE_USMO',"
        "'MCP_WRITE'))"
    )


def downgrade():
    raise RuntimeError("Proposal action list rollback requires a reviewed plan")
