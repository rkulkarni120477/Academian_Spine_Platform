"""Crawl results (worker) and evidence records for library sources (Phase E)."""

from importlib.resources import files

from alembic import op

revision = "0014_crawl_evidence"
down_revision = "0013_action_rejections"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("crawl_evidence.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Crawl and evidence rollback requires a reviewed rebuild plan")
