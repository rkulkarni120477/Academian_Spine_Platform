"""Drop the checkpoint-writes foreign key: LangGraph logs writes before their checkpoint (Phase F).

Tenant isolation does not depend on this key; RLS and the tenant-first primary key do.
"""

from alembic import op

revision = "0024_checkpoint_writes_no_fk"
down_revision = "0023_agent_checkpoints"


def upgrade():
    op.execute(
        "ALTER TABLE agent_checkpoint_writes DROP CONSTRAINT fk_agent_checkpoint_writes"
    )


def downgrade():
    raise RuntimeError("Checkpoint writes key rollback requires a reviewed rebuild plan")
