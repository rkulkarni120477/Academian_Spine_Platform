"""Backfill default ownership, composite constraints, FORCE RLS and governance.

Frozen Phase C migration. Future changes require a new revision.
"""

# Keep frozen SQL DDL readable as SQL; all other lint checks still apply.
# ruff: noqa: E501

import hashlib
from importlib.resources import files

import sqlalchemy as sa

from alembic import op
from spine_platform.db.schema import (
    DEFAULT_TENANT_ID,
    GLOBAL_REFERENCE,
    LEGACY,
    REFERENCE_READABLE,
    TENANT_TABLES,
    column_type,
)

revision = "0002_tenancy"
down_revision = "0001_reference"


def q(name):
    return '"' + name.replace('"', '""') + '"'


def short(name):
    return (
        name
        if len(name) <= 63
        else name[:48] + "_" + hashlib.sha256(name.encode()).hexdigest()[:12]
    )


def execute(sql):
    op.get_bind().exec_driver_sql(sql, execution_options={"no_parameters": True})


def normalize_type(value):
    return value.replace('"', "").replace("public.", "").upper()


def upgrade():
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    actual = set(inspector.get_table_names()) - {"alembic_version"}
    if actual != set(LEGACY["tables"]):
        raise RuntimeError("Unclassified/missing legacy tables; schema adoption review required")
    for name, spec in LEGACY["tables"].items():
        inspected_columns = inspector.get_columns(name)
        actual_columns = {c["name"] for c in inspected_columns}
        if actual_columns != {c["name"] for c in spec["columns"]}:
            raise RuntimeError(
                f"Schema drift in {name}; resolve organization_id/other column differences before tenancy migration"
            )
        for column in inspected_columns:
            expected = next(item for item in spec["columns"] if item["name"] == column["name"])
            expected_type = str(column_type(expected["type"]).compile(dialect=connection.dialect))
            actual_type = str(column["type"].compile(dialect=connection.dialect))
            if (
                normalize_type(expected_type) != normalize_type(actual_type)
                or expected["nullable"] != column["nullable"]
            ):
                raise RuntimeError(
                    f"Schema drift in {name}.{column['name']}; type/nullability review required"
                )

    execute("""
    CREATE TABLE tenants (
        id uuid PRIMARY KEY, slug varchar(100) NOT NULL UNIQUE, name varchar(255) NOT NULL,
        is_active boolean NOT NULL DEFAULT true, created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE TABLE tenant_memberships (
        tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
        user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
        role varchar(32) NOT NULL CONSTRAINT ck_membership_role CHECK (role IN ('CREATOR','SME_REVIEWER','ADMIN','VIEWER')),
        is_active boolean NOT NULL DEFAULT true, created_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (tenant_id, user_id)
    );
    CREATE TABLE action_proposals (
        id uuid PRIMARY KEY, tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
        agent_name varchar(100) NOT NULL, action varchar(40) NOT NULL,
        resource_type varchar(100) NOT NULL, resource_id varchar(100) NOT NULL,
        expected_revision integer NOT NULL CONSTRAINT ck_proposal_revision CHECK(expected_revision >= 0),
        change jsonb NOT NULL, proposal_hash varchar(64) NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT ck_proposal_action CHECK(action IN ('GENERATE_VERSION','UPDATE_ROWS','DELETE_SOURCE','ALIGN_CATALOGUE','NORMALIZE_USMO')),
        CONSTRAINT uq_proposal_exact UNIQUE(tenant_id,id,proposal_hash)
    );
    CREATE TABLE action_approvals (
        id uuid PRIMARY KEY, tenant_id uuid NOT NULL, proposal_id uuid NOT NULL,
        proposal_hash varchar(64) NOT NULL, approved_by uuid NOT NULL,
        actor_kind varchar(10) NOT NULL CONSTRAINT ck_human_only_approval CHECK(actor_kind = 'HUMAN'),
        approved_change jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY(tenant_id,proposal_id,proposal_hash) REFERENCES action_proposals(tenant_id,id,proposal_hash) ON DELETE RESTRICT,
        FOREIGN KEY(tenant_id,approved_by) REFERENCES tenant_memberships(tenant_id,user_id) ON DELETE RESTRICT,
        CONSTRAINT uq_one_approval_per_proposal UNIQUE(tenant_id,proposal_id)
    );
    """)
    connection.execute(
        sa.text(
            "INSERT INTO tenants(id,slug,name) VALUES(CAST(:id AS uuid),'legacy-default','Legacy default tenant')"
        ),
        {"id": DEFAULT_TENANT_ID},
    )
    connection.execute(
        sa.text(
            "INSERT INTO tenant_memberships(tenant_id,user_id,role,is_active) SELECT CAST(:id AS uuid),id,role::text,is_active FROM users"
        ),
        {"id": DEFAULT_TENANT_ID},
    )

    for name in sorted(TENANT_TABLES):
        table = q(name)
        execute(f"ALTER TABLE {table} ADD COLUMN tenant_id uuid")
        connection.execute(
            sa.text(f"UPDATE {table} SET tenant_id=CAST(:id AS uuid)"), {"id": DEFAULT_TENANT_ID}
        )
        execute(f"ALTER TABLE {table} ALTER COLUMN tenant_id SET NOT NULL")
        execute(
            f"ALTER TABLE {table} ADD CONSTRAINT {q(short('fk_' + name + '_tenant'))} FOREIGN KEY(tenant_id) REFERENCES tenants(id) ON DELETE RESTRICT"
        )
        primary = [c["name"] for c in LEGACY["tables"][name]["columns"] if c["primary_key"]]
        execute(
            f"ALTER TABLE {table} ADD CONSTRAINT {q(short('uq_' + name + '_tenant_pk'))} UNIQUE(tenant_id,{','.join(map(q, primary))})"
        )

    # Tenant-local natural uniqueness must not leak/conflict across tenants.
    for name in sorted(TENANT_TABLES):
        table = q(name)
        for constraint in inspector.get_unique_constraints(name):
            columns = constraint["column_names"]
            if "tenant_id" in columns:
                continue
            execute(f"ALTER TABLE {table} DROP CONSTRAINT {q(constraint['name'])}")
            execute(
                f"ALTER TABLE {table} ADD CONSTRAINT {q(constraint['name'])} UNIQUE(tenant_id,{','.join(map(q, columns))})"
            )
        for index in LEGACY["tables"][name]["indexes"]:
            if index["unique"]:
                execute(f"DROP INDEX {q(index['name'])}")
                expressions = ",".join(index["expressions"])
                where = f" WHERE {index['where']}" if index["where"] else ""
                execute(
                    f"CREATE UNIQUE INDEX {q(index['name'])} ON {table}(tenant_id,{expressions}){where}"
                )

    # Keep legacy FK actions, adding tenant-bound FKs. PG >=15 supports the
    # column list so optional SET NULL relationships never null tenant_id.
    for name in sorted(TENANT_TABLES):
        for index, fk in enumerate(LEGACY["tables"][name]["foreign_keys"]):
            target = fk["target"][0].split(".")[0]
            if target in TENANT_TABLES:
                target_columns = [item.split(".")[1] for item in fk["target"]]
            elif target == "users":
                target = "tenant_memberships"
                target_columns = ["user_id"]
            else:
                continue
            local_columns = fk["columns"]
            action = fk["ondelete"] or "NO ACTION"
            if action == "SET NULL":
                action += " (" + ",".join(map(q, local_columns)) + ")"
            constraint = short(f"fk_{name}_tenant_{index}")
            execute(
                f"ALTER TABLE {q(name)} ADD CONSTRAINT {q(constraint)} FOREIGN KEY(tenant_id,{','.join(map(q, local_columns))}) REFERENCES {q(target)}(tenant_id,{','.join(map(q, target_columns))}) ON DELETE {action}"
            )

    execute(files("spine_platform.db").joinpath("security.sql").read_text(encoding="utf-8"))
    for name in sorted(
        TENANT_TABLES | {"tenant_memberships", "action_proposals", "action_approvals", "tenants"}
    ):
        field = "id" if name == "tenants" else "tenant_id"
        execute(f"ALTER TABLE {q(name)} ENABLE ROW LEVEL SECURITY")
        execute(f"ALTER TABLE {q(name)} FORCE ROW LEVEL SECURITY")
        execute(
            f"CREATE POLICY tenant_isolation ON {q(name)} FOR ALL TO PUBLIC USING ({q(field)} = current_tenant_id()) WITH CHECK ({q(field)} = current_tenant_id())"
        )

    execute("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC")
    execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    groups = "spine_api,spine_worker,spine_human_approver,spine_reference_importer"
    execute(f"GRANT USAGE ON SCHEMA public TO {groups}")
    tenant_names = ",".join(
        q(n)
        for n in sorted(
            TENANT_TABLES
            | {"tenants", "tenant_memberships", "action_proposals", "action_approvals"}
        )
    )
    execute(f"GRANT SELECT ON {tenant_names} TO spine_api,spine_worker,spine_human_approver")
    execute(
        "GRANT SELECT(id,email,name,cognito_sub,is_active,created_at,updated_at) ON users TO spine_api,spine_worker,spine_human_approver"
    )
    business = TENANT_TABLES - {"audit_events", "approvals", "publication_records"}
    execute(
        f"GRANT INSERT,UPDATE,DELETE ON {','.join(q(n) for n in sorted(business))} TO spine_api"
    )
    system_tables = {
        "generation_jobs",
        "generation_reasoning_chunks",
        "crosswalk_jobs",
        "spine_enrichment_batch",
        "spine_enrichment_log",
        "standards_page_cache",
        "standards_extract_cache",
        "ai_usage",
        "api_request_logs",
    }
    execute(
        f"GRANT INSERT,UPDATE,DELETE ON {','.join(q(n) for n in sorted(system_tables))} TO spine_worker"
    )
    execute("GRANT INSERT ON action_proposals,audit_events TO spine_api,spine_worker")
    execute(
        "GRANT INSERT ON action_approvals,approvals,publication_records,audit_events TO spine_human_approver"
    )
    execute(
        "GRANT UPDATE(status,approved_at,published_at) ON spine_versions TO spine_human_approver"
    )
    execute("GRANT UPDATE(status) ON spines TO spine_human_approver")
    execute(
        f"GRANT SELECT ON {','.join(q(n) for n in sorted(REFERENCE_READABLE))} TO spine_api,spine_worker,spine_human_approver"
    )
    execute(
        f"GRANT SELECT,INSERT,UPDATE,DELETE ON {','.join(q(n) for n in sorted(GLOBAL_REFERENCE))} TO spine_reference_importer"
    )
    execute(
        "ALTER DEFAULT PRIVILEGES FOR ROLE spine_schema_owner IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC"
    )


def downgrade():
    raise RuntimeError(
        "Automatic removal of tenant isolation is prohibited; use a reviewed export/rebuild rollback plan"
    )
