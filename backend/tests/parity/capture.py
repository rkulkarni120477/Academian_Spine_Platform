"""Capture export outputs and the route/role contract from whichever ``app`` package is importable.

The same functions run against the read-only reference code (to write goldens, see
``generate_goldens.py``) and against the target backend (see ``test_export_parity.py``
and ``test_route_contract.py``). Nothing here touches a database.

Fixtures are fixed and synthetic. Values are deterministic and contain no user data.
"""

from __future__ import annotations

import io
import uuid
from typing import Any

import openpyxl

# ---------------------------------------------------------------------------
# Fixed fixtures
# ---------------------------------------------------------------------------

NATIONAL_HEADER_LEN = 14

# Exercises: plain text, a number-as-text, a comma, an embedded quote, a
# newline, and a formula-like value that the export must neutralise.
NATIONAL_FIXTURE_ROWS: list[list[str]] = [
    [
        "CID-001",
        "Cluster A",
        "Pathway One",
        "Level 1",
        "Domain X",
        "Identify threats, risks, and controls.",
        "CRED-A",
        "OBJ-1",
        "WS-100",
        "Tool category",
        "STD-REF-1",
        "Apply",
        "12",
        "Written exam",
    ],
    [
        "CID-002",
        "Cluster A",
        "Pathway One",
        "Level 2",
        "Domain Y",
        'Say "hello"\nthen stop',
        "CRED-A",
        "OBJ-2",
        "WS-101",
        "",
        "STD-REF-2",
        "Analyse",
        "8",
        "Lab simulation",
    ],
    [
        "CID-003",
        "Cluster B",
        "Pathway Two",
        "Level 1",
        "Domain Z",
        "=SUM(1,2) risky formula",
        "CRED-B",
        "OBJ-3",
        "WS-102",
        "Tool",
        "",
        "Evaluate",
        "4",
        "Performance task",
    ],
]

NATIONAL_SELF_CHECK: dict[str, Any] = {
    "row_count": 3,
    "total_hours": 24,
    "simulation_lab_count": 1,
    "quality_pass": True,
    "validation_status": "PASS",
}

# Stable concept ids for the CRE fixture (uuid5 keeps them deterministic).
_CRE_NAMESPACE = uuid.UUID("6f1c2d3e-4a5b-4c6d-8e7f-9a0b1c2d3e4f")
CRE_FIXTURE_ROW_COUNT = 3


def _cre_fixture_rows(profile: Any) -> list[Any]:
    from app.export.cre.readiness import ResolvedRow  # imported lazily: needs the app package

    mapped = [m for m in profile.physical_columns() if m.field_role != "UNRESOLVED"]
    rows = []
    for i in range(CRE_FIXTURE_ROW_COUNT):
        values = {f"{m.group_key}.{m.name}": f"v{i + 1}-{m.group_key}.{m.name}" for m in mapped}
        rows.append(ResolvedRow(concept_id=uuid.uuid5(_CRE_NAMESPACE, f"concept-{i}"), values=values))
    return rows


# ---------------------------------------------------------------------------
# Cell readers (deterministic: no timestamps, no packaging metadata)
# ---------------------------------------------------------------------------


def read_cells(content: bytes) -> dict[str, list[list[str | None]]]:
    workbook = openpyxl.load_workbook(io.BytesIO(content), data_only=False)
    out: dict[str, list[list[str | None]]] = {}
    for ws in workbook.worksheets:
        rows = []
        for row in ws.iter_rows(values_only=True):
            rows.append(["" if v is None else str(v) for v in row])
        out[ws.title] = rows
    return out


def read_sheet_states(content: bytes) -> dict[str, str]:
    workbook = openpyxl.load_workbook(io.BytesIO(content))
    return {ws.title: ws.sheet_state for ws in workbook.worksheets}


# ---------------------------------------------------------------------------
# Export paths
# ---------------------------------------------------------------------------


def capture_national() -> dict[str, Any]:
    from app.export.csv_builder import build_csv_bytes
    from app.export.xlsx_builder import build_xlsx_bytes

    csv_bytes = build_csv_bytes(NATIONAL_FIXTURE_ROWS)
    xlsx_bytes = build_xlsx_bytes(NATIONAL_FIXTURE_ROWS, self_check=NATIONAL_SELF_CHECK)
    return {
        "csv_bytes": csv_bytes,
        "xlsx_cells": read_cells(xlsx_bytes),
        "xlsx_sheet_states": read_sheet_states(xlsx_bytes),
    }


def capture_cre() -> dict[str, Any]:
    from app.export.cre.builder import build_workbook
    from app.export.cre.constants import CRE_DEFAULT_PROFILE_ID, CRE_DEFAULT_PROFILE_VERSION
    from app.export.cre.profile import load_export_profile

    profile = load_export_profile(CRE_DEFAULT_PROFILE_ID, CRE_DEFAULT_PROFILE_VERSION)
    built = build_workbook(profile, _cre_fixture_rows(profile))
    return {
        "profile_id": profile.profile_id,
        "profile_version": profile.profile_version,
        "content_sha256": built.content_sha256,
        "cells": read_cells(built.content),
        "sheet_states": read_sheet_states(built.content),
    }


# ---------------------------------------------------------------------------
# Route and role contract
# ---------------------------------------------------------------------------


def _dependency_names(dependant: Any) -> list[str]:
    names: list[str] = []
    for sub in getattr(dependant, "dependencies", []) or []:
        call = sub.call
        qual = getattr(call, "__qualname__", None) or getattr(call, "__name__", repr(call))
        module = getattr(call, "__module__", "")
        names.append(f"{module}.{qual}")
        names.extend(_dependency_names(sub))
    return names


def capture_routes(app: Any) -> list[dict[str, Any]]:
    from fastapi.routing import APIRoute

    routes = []
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        routes.append(
            {
                "path": route.path,
                "methods": sorted(route.methods or []),
                "dependencies": sorted(set(_dependency_names(route.dependant))),
            }
        )
    return sorted(routes, key=lambda r: (r["path"], ",".join(r["methods"])))


def capture_roles() -> dict[str, Any]:
    from app.admin.catalogue import PERMISSION_CATALOGUE
    from app.db.enums import UserRole

    capabilities = {}
    for row in PERMISSION_CATALOGUE:
        capabilities[str(row["code"]).strip()] = sorted(str(role) for role in row["roles"])
    return {
        "user_roles": sorted(role.value for role in UserRole),
        "capability_roles": dict(sorted(capabilities.items())),
    }


def capture_route_contract() -> dict[str, Any]:
    from app.main import app

    return {"routes": capture_routes(app), "roles": capture_roles()}


def capture_all() -> dict[str, Any]:
    return {
        "national": capture_national(),
        "cre": capture_cre(),
        "route_contract": capture_route_contract(),
    }
