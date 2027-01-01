"""Column lists and values for the row writes: the 14 national fields plus the K-12 JSON columns."""

from __future__ import annotations

import json
from typing import Any

from spine_platform.export.national import NATIONAL_FIELDS

JSON_COLUMNS = ("k12_fields", "certificates", "usmo_objectives")
_JSON_CAST = {
    "k12_fields": "CAST(:k12_fields AS jsonb)",
    "certificates": "CAST(:certificates AS jsonb)",
    "usmo_objectives": "CAST(:usmo_objectives AS jsonb)",
}


def update_assignments() -> str:
    parts = [f"{name} = :{name}" for name in NATIONAL_FIELDS]
    parts += [f"{name} = {_JSON_CAST[name]}" for name in JSON_COLUMNS]
    return ", ".join(parts)


def insert_columns() -> str:
    return ", ".join((*NATIONAL_FIELDS, *JSON_COLUMNS))


def insert_values() -> str:
    parts = [f":{name}" for name in NATIONAL_FIELDS]
    parts += [_JSON_CAST[name] for name in JSON_COLUMNS]
    return ", ".join(parts)


def sql_values(item: dict[str, Any]) -> dict[str, Any]:
    """Bind values for one resolved row: national fields, hours as int, JSON columns as text."""
    values: dict[str, Any] = {name: item[name] for name in NATIONAL_FIELDS}
    values["suggested_instr_hours"] = int(values["suggested_instr_hours"])
    k12 = item.get("k12_fields")
    usmo = item.get("usmo_objectives")
    values["k12_fields"] = json.dumps(k12) if k12 is not None else None
    values["certificates"] = json.dumps(item.get("certificates") or {})
    values["usmo_objectives"] = json.dumps(usmo) if usmo is not None else None
    return values
