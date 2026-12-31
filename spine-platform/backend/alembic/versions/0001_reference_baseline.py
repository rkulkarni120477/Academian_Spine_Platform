"""Frozen reference ORM schema, not a live database adoption or data import."""

import hashlib
import json
from importlib.resources import files

from sqlalchemy import inspect

from alembic import op
from spine_platform.db.schema import LEGACY

revision = "0001_reference"
down_revision = None
FROZEN_SHA256 = "8df1055e84cc7b81d766482df0989c3ad50a115596ce053aaa829d77629fcda7"


def upgrade():
    snapshot = files("spine_platform.db").joinpath("legacy_schema.json").read_bytes()
    canonical = json.dumps(json.loads(snapshot), sort_keys=True, separators=(",", ":")).encode()
    if hashlib.sha256(canonical).hexdigest() != FROZEN_SHA256:
        raise RuntimeError("Frozen baseline snapshot changed; use a new reviewed migration")
    existing = set(inspect(op.get_bind()).get_table_names()) - {"alembic_version"}
    if existing:
        raise RuntimeError(
            "Baseline requires an empty database; "
            "adoption needs a separately reviewed schema comparison"
        )
    for statement in LEGACY["ddl"]:
        op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def downgrade():
    raise RuntimeError(
        "Automatic baseline deletion is disabled; "
        "use a reviewed disposable rebuild or cutover rollback"
    )
