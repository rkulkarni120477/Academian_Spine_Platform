"""National 14-column export: CSV and XLSX of an approved or published version.

Gate: the version must be APPROVED or PUBLISHED and must pass the mechanical check.
The export reads persisted rows only and never mutates them.
"""

from __future__ import annotations

import csv
import io
from typing import Final

from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Spine, SpineRow, SpineVersion, VersionStatus
from app.db.session import set_tenant_context
from app.export.safety import export_safe_cell
from app.services.identity import Principal
from app.services.spine.authoring import ConflictError, get_version, require_reader
from app.services.spine.contract import CSV_HEADER, FIELD_TO_HEADER, mechanical_check

EXPORTABLE: Final[frozenset[VersionStatus]] = frozenset(
    {VersionStatus.APPROVED, VersionStatus.PUBLISHED}
)
SHEET_NAME: Final[str] = "Spine"
CSV_MEDIA_TYPE: Final[str] = "text/csv; charset=utf-8"
XLSX_MEDIA_TYPE: Final[str] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _ordered_rows(db: Session, version: SpineVersion) -> list[list[str]]:
    rows = db.scalars(
        select(SpineRow).where(SpineRow.version_id == version.id).order_by(SpineRow.position)
    ).all()
    return [[getattr(row, name) for name in FIELD_TO_HEADER] for row in rows]


def _checked_rows(
    db: Session, principal: Principal, spine: Spine, version: SpineVersion
) -> list[list[str]]:
    require_reader(principal)
    set_tenant_context(db, principal.tenant.id)
    # Reuse the same visibility rules as every other read (viewers see published only).
    get_version(db, principal, spine, version.id)
    if version.status not in EXPORTABLE:
        raise ConflictError("only approved or published versions can be exported")
    rows = _ordered_rows(db, version)
    report = mechanical_check([dict(zip(FIELD_TO_HEADER, row, strict=True)) for row in rows])
    if not report.passed:
        raise ConflictError("mechanical validation must pass before export")
    return rows


def build_csv(db: Session, principal: Principal, spine: Spine, version: SpineVersion) -> bytes:
    rows = _checked_rows(db, principal, spine, version)
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow([export_safe_cell(name) for name in CSV_HEADER])
    for row in rows:
        writer.writerow([export_safe_cell(cell) for cell in row])
    return buffer.getvalue().encode("utf-8")


def build_xlsx(db: Session, principal: Principal, spine: Spine, version: SpineVersion) -> bytes:
    rows = _checked_rows(db, principal, spine, version)
    workbook = Workbook()
    sheet = workbook.create_sheet(SHEET_NAME)
    workbook.remove(workbook.worksheets[0])
    sheet.append([export_safe_cell(name) for name in CSV_HEADER])
    for row in rows:
        sheet.append([export_safe_cell(cell) for cell in row])
    sheet.freeze_panes = "A2"
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
