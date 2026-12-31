"""Explicitly freeze reference ORM schema (not data); no DB/network/reference writes."""

import hashlib
import importlib.util
import json
import platform
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
TARGET = ROOT / "spine-platform/backend/src/spine_platform/db"


def main():
    platform.uname()
    spec = importlib.util.spec_from_file_location(
        "reference_guard", ROOT / "spine-platform/parity/oracle.py"
    )
    oracle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(oracle)
    oracle.install_guards()
    oracle.load_reference()
    import app.db.registry  # noqa: F401
    from app.db.base import Base
    from sqlalchemy import create_mock_engine
    from sqlalchemy.schema import CheckConstraint, UniqueConstraint

    ddl = []
    engine = create_mock_engine(
        "postgresql://",
        lambda statement, *a, **k: ddl.append(
            str(statement.compile(dialect=engine.dialect)).strip()
        ),
    )
    Base.metadata.create_all(engine)
    tables = {}
    kinds = set()
    for name, table in sorted(Base.metadata.tables.items()):
        columns = []
        for column in table.columns:
            kind = type(column.type).__name__
            kinds.add(kind)
            spec = {"kind": kind}
            if kind == "ARRAY":
                spec["item_type"] = {
                    "kind": type(column.type.item_type).__name__,
                    "length": getattr(column.type.item_type, "length", None),
                }
            for key in ["length", "timezone", "name", "enums", "precision", "scale", "native_enum"]:
                value = getattr(column.type, key, None)
                if value is not None:
                    spec[key] = value
            columns.append(
                {
                    "name": column.name,
                    "type": spec,
                    "nullable": column.nullable,
                    "primary_key": column.primary_key,
                    "computed": str(column.computed.sqltext)
                    if column.computed is not None
                    else None,
                    "default": str(column.server_default.arg)
                    if column.server_default is not None and hasattr(column.server_default, "arg")
                    else None,
                }
            )
        tables[name] = {
            "columns": columns,
            "foreign_keys": sorted(
                [
                    {
                        "name": fk.name,
                        "columns": [e.parent.name for e in fk.elements],
                        "target": [e.target_fullname for e in fk.elements],
                        "ondelete": fk.ondelete,
                        "use_alter": fk.use_alter,
                    }
                    for fk in table.foreign_key_constraints
                ],
                key=lambda item: str(item["columns"]),
            ),
            "unique": [
                {"name": c.name, "columns": [col.name for col in c.columns]}
                for c in table.constraints
                if isinstance(c, UniqueConstraint)
            ],
            "checks": [
                {"name": c.name, "sql": str(c.sqltext)}
                for c in table.constraints
                if isinstance(c, CheckConstraint)
            ],
            "indexes": [
                {
                    "name": i.name,
                    "unique": i.unique,
                    "expressions": [
                        str(
                            e.compile(
                                dialect=engine.dialect, compile_kwargs={"include_table": False}
                            )
                        )
                        for e in i.expressions
                    ],
                    "using": i.dialect_options["postgresql"].get("using", False),
                    "where": str(i.dialect_options["postgresql"]["where"])
                    if i.dialect_options["postgresql"].get("where") is not None
                    else None,
                    "ops": dict(i.dialect_options["postgresql"].get("ops", {})),
                }
                for i in sorted(table.indexes, key=lambda index: index.name)
            ],
        }
    manifest = {
        "source": "Read-only reference SQLAlchemy ORM metadata; not a production DB inspection",
        "reference_manifest_sha256": hashlib.sha256(
            (ROOT / "spine-platform/parity/golden/manifest.json").read_bytes()
        ).hexdigest(),
        "tables": tables,
        "ddl": ddl,
    }
    TARGET.mkdir(parents=True, exist_ok=True)
    (TARGET / "legacy_schema.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Captured {len(tables)} tables, {len(ddl)} DDL statements; types: {sorted(kinds)}")


if __name__ == "__main__":
    main()
