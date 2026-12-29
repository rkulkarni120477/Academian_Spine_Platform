"""K-12 row fields: nullable JSONB on spine_rows for standard refs, USMO IDs, certificates.

The 14-column national projection is unchanged. The extra K-12 fields live only in this column.

Revision ID: 0012_k12
Revises: 0011_authority
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0012_k12"
down_revision: str | None = "0011_authority"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "spine_rows",
        sa.Column("k12_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("spine_rows", "k12_fields")
