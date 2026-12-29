"""CRE 233-column workbook export: one APPROVED or PUBLISHED version, persisted rows only.

Gate order: reader role, then viewer visibility (viewers see PUBLISHED only; other
versions are reported as not found), then status (APPROVED or PUBLISHED), then the
mechanical check on the stored national rows. The export reads and never writes.
Formula-like cells are neutralised by the builder through ``export/safety.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Spine, SpineRow, SpineVersion, VersionStatus
from app.db.session import set_tenant_context
from app.export.cre.builder import XLSX_MEDIA_TYPE, build_workbook
from app.export.cre.profile import ExportProfile, load_export_profile
from app.export.cre.resolve import BLOCK_NO_VALUES, resolve_rows
from app.services.identity import Principal
from app.services.spine.authoring import (
    DRAFT_READER_ROLES,
    ConflictError,
    NotFoundError,
    get_version,
    require_reader,
)
from app.services.spine.contract import FIELD_TO_HEADER, mechanical_check

CRE_PROFILE_ID: Final[str] = "CRE_USMO"
CRE_PROFILE_VERSION: Final[int] = 1
EXPORTABLE: Final[frozenset[VersionStatus]] = frozenset(
    {VersionStatus.APPROVED, VersionStatus.PUBLISHED}
)


@dataclass(frozen=True)
class CreWorkbook:
    content: bytes
    media_type: str
    filename: str
    row_count: int
    output_sha256: str
    content_sha256: str
    warnings: list[dict[str, Any]]


def load_profile() -> ExportProfile:
    return load_export_profile(CRE_PROFILE_ID, CRE_PROFILE_VERSION)


def build_cre_workbook(
    db: Session, principal: Principal, spine: Spine, version: SpineVersion
) -> CreWorkbook:
    require_reader(principal)
    set_tenant_context(db, principal.tenant.id)
    # Same lookup as every other read; a version outside this spine is not found.
    get_version(db, principal, spine, version.id)
    if (
        principal.membership.role not in DRAFT_READER_ROLES
        and version.status != VersionStatus.PUBLISHED
    ):
        raise NotFoundError("not found")
    if version.status not in EXPORTABLE:
        raise ConflictError("only approved or published versions can be exported")

    stored = db.scalars(
        select(SpineRow).where(SpineRow.version_id == version.id).order_by(SpineRow.position)
    ).all()
    if not stored:
        raise ConflictError("the version has no rows to export")
    dicts = [{name: getattr(row, name) for name in FIELD_TO_HEADER} for row in stored]
    if not mechanical_check(dicts).passed:
        raise ConflictError("mechanical validation must pass before export")

    profile = load_profile()
    resolution = resolve_rows(profile, dicts, [row.id for row in stored])
    if any(b["code"] == BLOCK_NO_VALUES for b in resolution.blocking):
        raise ConflictError("no CRE authority data is available for this version")
    if resolution.blocking:
        raise ConflictError("a resolved value cannot be exported")
    built = build_workbook(profile, resolution.rows)
    return CreWorkbook(
        content=built.content,
        media_type=XLSX_MEDIA_TYPE,
        filename=f"cre-{spine.id}-v{version.version_number}.xlsx",
        row_count=len(resolution.rows),
        output_sha256=built.output_sha256,
        content_sha256=built.content_sha256,
        warnings=resolution.warnings,
    )
