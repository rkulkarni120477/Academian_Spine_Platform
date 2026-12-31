"""Frozen reference Core metadata plus explicit tenant ownership classification.

Reference business services are not imported at runtime. Domain ORM ports are a
later phase; these complete Core definitions preserve their physical contracts.
"""

import json
from importlib.resources import files

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

DEFAULT_TENANT_ID = "00000000-0000-4000-8000-000000000001"
GLOBAL_REFERENCE = frozenset(
    {
        "taxonomy",
        "usmo_registry",
        "usmo_registry_revisions",
        "usmo_registry_replacements",
    }
)
REFERENCE_READABLE = GLOBAL_REFERENCE - {
    "catalog_source_artifacts",
    "catalog_import_jobs",
    "catalog_import_issues",
}
IDENTITY_TABLES = frozenset(
    {
        "users",
        "auth_sessions",
        "mcp_oauth_clients",
        "mcp_oauth_codes",
        "mcp_oauth_tokens",
        "mcp_oauth_refresh_tokens",
    }
)


def baseline():
    return json.loads(files(__package__).joinpath("legacy_schema.json").read_text(encoding="utf-8"))


LEGACY = baseline()
# Legacy library tables replaced by migration 0008 (Phase E). Their replacements,
# library_sources and spine_source_bindings, are checked by test_spine_library_api.py.
REPLACED_LIBRARY_TABLES = frozenset(
    {"library_sources", "library_source_revisions", "spine_library_bindings"}
)
# Legacy catalogue tables replaced by migration 0016 (Phase E). The replacements,
# catalog_versions, catalog_items and alignments, are checked by test_catalogues_api.py.
REPLACED_CATALOG_TABLES = frozenset(
    {
        "catalogs",
        "catalog_versions",
        "catalog_items",
        "catalog_source_artifacts",
        "catalog_import_jobs",
        "catalog_import_issues",
        "concept_alignments",
    }
)

TENANT_TABLES = (
    frozenset(LEGACY["tables"])
    - GLOBAL_REFERENCE
    - IDENTITY_TABLES
    - REPLACED_LIBRARY_TABLES
    - REPLACED_CATALOG_TABLES
)


def column_type(spec):
    kind = spec["kind"]
    if kind == "Enum":
        return sa.Enum(*spec["enums"], name=spec["name"], native_enum=spec["native_enum"])
    if kind == "ARRAY":
        return pg.ARRAY(column_type(spec["item_type"]))
    if kind == "String":
        return sa.String(spec.get("length"))
    if kind == "DateTime":
        return sa.DateTime(timezone=spec.get("timezone", False))
    if kind == "Numeric":
        return sa.Numeric(precision=spec.get("precision"), scale=spec.get("scale"))
    if kind in {"UUID", "JSONB", "TSVECTOR"}:
        return getattr(pg, kind)()
    return getattr(sa, kind)()


def legacy_metadata():
    metadata = sa.MetaData()
    for name, spec in LEGACY["tables"].items():
        columns = []
        for item in spec["columns"]:
            args = [sa.Computed(item["computed"], persisted=True)] if item.get("computed") else []
            columns.append(
                sa.Column(
                    item["name"],
                    column_type(item["type"]),
                    *args,
                    nullable=item["nullable"],
                    primary_key=item["primary_key"],
                    server_default=sa.text(item["default"])
                    if item["default"] is not None
                    else None,
                )
            )
        table = sa.Table(name, metadata, *columns)
        for item in spec["unique"]:
            table.append_constraint(sa.UniqueConstraint(*item["columns"], name=item["name"]))
        for item in spec["checks"]:
            table.append_constraint(sa.CheckConstraint(item["sql"], name=item["name"]))
    for name, spec in LEGACY["tables"].items():
        table = metadata.tables[name]
        for item in spec["foreign_keys"]:
            table.append_constraint(
                sa.ForeignKeyConstraint(
                    item["columns"],
                    item["target"],
                    name=item["name"],
                    ondelete=item["ondelete"],
                    use_alter=item["use_alter"],
                )
            )
        for item in spec["indexes"]:
            kwargs = {}
            if item["using"]:
                kwargs["postgresql_using"] = item["using"]
            if item["where"]:
                kwargs["postgresql_where"] = sa.text(item["where"])
            if item["ops"]:
                kwargs["postgresql_ops"] = item["ops"]
            index = sa.Index(
                item["name"],
                *[sa.text(e) for e in item["expressions"]],
                unique=item["unique"],
                **kwargs,
            )
            index._set_parent(table)
    return metadata
