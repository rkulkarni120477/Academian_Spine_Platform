"""14-column national export (CSV or XLSX) from persisted rows. Reads and never writes.

Same gates as the CRE export (reference app/services/export/national.py): reader role, viewer
visibility (PUBLISHED only), status APPROVED or PUBLISHED, then the mechanical check.
"""

from __future__ import annotations

import io
import uuid
from typing import Any

import openpyxl
import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.export.national import (
    CSV_MEDIA_TYPE,
    NATIONAL_FIELDS,
    NATIONAL_HEADER,
    build_national_csv,
    export_safe_cell,
)
from spine_platform.spines.core import DRAFT_READER_ROLES, READER_ROLES, CoreActor, CoreError
from spine_platform.spines.validation import mechanical_check

EXPORTABLE = frozenset({"APPROVED", "PUBLISHED"})
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
SHEET_NAME = "Spine"


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def _checked_rows(
    engine: Engine, actor: CoreActor, spine_id: uuid.UUID, version_id: uuid.UUID
) -> tuple[list[list[Any]], int]:
    if not actor.roles.intersection(READER_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    with _session(engine, actor) as session, session.begin():
        version = (
            session.execute(
                sa.text(
                    "SELECT v.version_number, v.status FROM spine_versions v "
                    "WHERE v.id = :version AND v.spine_id = :spine"
                ),
                {"version": version_id, "spine": spine_id},
            )
            .mappings()
            .one_or_none()
        )
        if version is None:
            raise CoreError(404, "NOT_FOUND", "not found")
        if not actor.roles.intersection(DRAFT_READER_ROLES) and version["status"] != "PUBLISHED":
            raise CoreError(404, "NOT_FOUND", "not found")
        if version["status"] not in EXPORTABLE:
            raise CoreError(409, "CONFLICT", "only approved or published versions can be exported")
        columns = ", ".join(NATIONAL_FIELDS)
        rows = (
            session.execute(
                sa.text(
                    f"SELECT {columns} FROM spine_rows "
                    "WHERE spine_version_id = :version ORDER BY row_order"
                ),
                {"version": version_id},
            )
            .mappings()
            .all()
        )
    dicts = [dict(row) for row in rows]
    if not mechanical_check(dicts).passed:
        raise CoreError(409, "CONFLICT", "mechanical validation must pass before export")
    values = [[row[name] for name in NATIONAL_FIELDS] for row in dicts]
    for row in values:
        row[12] = str(row[12])  # suggested_instr_hours is an integer column
    return values, int(version["version_number"])


def export_national(
    engine: Engine, actor: CoreActor, spine_id: uuid.UUID, version_id: uuid.UUID, fmt: str
) -> tuple[bytes, str, str]:
    """Return (body, media type, filename) for csv or xlsx."""
    if fmt not in ("csv", "xlsx"):
        raise CoreError(404, "NOT_FOUND", "not found")
    rows, version_number = _checked_rows(engine, actor, spine_id, version_id)
    filename = f"spine-{spine_id}-v{version_number}.{fmt}"
    if fmt == "csv":
        return build_national_csv(rows), CSV_MEDIA_TYPE, filename
    workbook = openpyxl.Workbook()
    sheet = workbook.create_sheet(SHEET_NAME)
    workbook.remove(workbook.worksheets[0])
    sheet.append([export_safe_cell(name) for name in NATIONAL_HEADER])
    for row in rows:
        sheet.append([export_safe_cell(cell) for cell in row])
    sheet.freeze_panes = "A2"
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue(), XLSX_MEDIA_TYPE, filename


__all__ = ["export_national"]
