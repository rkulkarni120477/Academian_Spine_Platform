"""CRE 233-column workbook export from persisted rows (INV-2). Reads and never writes.

Gate order (reference app/services/export/cre.py): reader role, then viewer visibility (viewers
see PUBLISHED only; other versions answer not found), then status (APPROVED or PUBLISHED), then
the mechanical check on the stored national rows, then the resolver's blocking conditions.
Only fixed condition codes reach the caller.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Final

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.export.cre.builder import XLSX_MEDIA_TYPE, build_workbook
from spine_platform.export.cre.profile import ExportProfile, load_export_profile
from spine_platform.export.cre.resolve import (
    AlignmentInput,
    AuthorityEntry,
    ConceptInput,
    ReferenceData,
    resolve_rows,
)
from spine_platform.export.national import NATIONAL_FIELDS
from spine_platform.spines.core import DRAFT_READER_ROLES, READER_ROLES, CoreActor, CoreError
from spine_platform.spines.validation import mechanical_check
from spine_platform.taxonomy.service import K12_SUBJECT, active_names

CRE_PROFILE_ID: Final[str] = "CRE_USMO"
CRE_PROFILE_VERSION: Final[int] = 1
EXPORTABLE: Final[frozenset[str]] = frozenset({"APPROVED", "PUBLISHED"})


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


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def _load_concepts(
    session: Any, row_ids: list[uuid.UUID], positions: dict[uuid.UUID, int], row_values: dict
) -> tuple[list[ConceptInput], ReferenceData]:
    """Persisted concepts, USMO entries, alignments and reference lookups for one version."""
    concept_rows = (
        session.execute(
            sa.text(
                "SELECT c.id, c.status, c.spine_row_id, c.usmo_entry_id, e.usmo_id, e.title, "
                "e.k12_subject_code FROM concepts c "
                "LEFT JOIN usmo_entries e ON e.id = c.usmo_entry_id "
                "WHERE c.spine_row_id = ANY(:rows)"
            ),
            {"rows": row_ids},
        )
        .mappings()
        .all()
    )
    concept_rows = sorted(
        concept_rows,
        key=lambda c: (positions[c["spine_row_id"]], str(c["id"])),
    )
    concept_ids = [c["id"] for c in concept_rows] or [uuid.UUID(int=0)]
    alignments: dict[uuid.UUID, list[AlignmentInput]] = {}
    for row in (
        session.execute(
            sa.text(
                "SELECT a.concept_id, a.status, cv.catalog_key, cv.status AS catalog_status, "
                "ci.external_id, ci.title, ci.uri FROM alignments a "
                "JOIN tenant_catalog_items ci ON ci.id = a.catalog_item_id "
                "JOIN tenant_catalog_versions cv ON cv.id = ci.catalog_version_id "
                "WHERE a.concept_id = ANY(:concepts) "
                "ORDER BY cv.catalog_key, ci.external_id"
            ),
            {"concepts": concept_ids},
        )
        .mappings()
        .all()
    ):
        alignments.setdefault(row["concept_id"], []).append(
            AlignmentInput(
                status=row["status"],
                catalog_key=row["catalog_key"],
                catalog_version_status=row["catalog_status"],
                external_id=row["external_id"],
                title=row["title"],
                uri=row["uri"],
            )
        )
    inputs = [
        ConceptInput(
            concept_id=c["id"],
            status=c["status"],
            spine_row=row_values[c["spine_row_id"]],
            usmo=(
                AuthorityEntry(c["usmo_id"], c["title"], c["k12_subject_code"])
                if c["usmo_id"] is not None
                else None
            ),
            alignments=tuple(alignments.get(c["id"], ())),
        )
        for c in concept_rows
    ]
    active_keys = frozenset(
        session.execute(
            sa.text("SELECT catalog_key FROM tenant_catalog_versions WHERE status = 'ACTIVE'")
        )
        .scalars()
        .all()
    )
    reference = ReferenceData(
        subject_names=active_names(session, K12_SUBJECT),
        active_catalog_keys=active_keys,
    )
    return inputs, reference


def build_cre_workbook(
    engine: Engine, actor: CoreActor, spine_id: uuid.UUID, version_id: uuid.UUID
) -> CreWorkbook:
    if not actor.roles.intersection(READER_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    with _session(engine, actor) as session, session.begin():
        version = (
            session.execute(
                sa.text(
                    "SELECT v.id, v.version_number, v.status, s.name FROM spine_versions v "
                    "JOIN spines s ON s.id = v.spine_id "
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
        stored = (
            session.execute(
                sa.text(
                    f"SELECT id, row_order, {columns} FROM spine_rows "
                    "WHERE spine_version_id = :version ORDER BY row_order"
                ),
                {"version": version_id},
            )
            .mappings()
            .all()
        )
        if not stored:
            raise CoreError(409, "CONFLICT", "the version has no rows to export")
        dicts = [{name: row[name] for name in NATIONAL_FIELDS} for row in stored]
        if not mechanical_check(dicts).passed:
            raise CoreError(409, "CONFLICT", "mechanical validation must pass before export")

        profile = load_profile()
        row_ids = [row["id"] for row in stored]
        positions = {row["id"]: row["row_order"] for row in stored}
        row_values = {
            row["id"]: {name: str(row[name] or "") for name in NATIONAL_FIELDS} for row in stored
        }
        concepts, reference = _load_concepts(session, row_ids, positions, row_values)

    resolution = resolve_rows(profile, concepts, reference)
    if resolution.blocking:
        codes = sorted({b["code"] for b in resolution.blocking})
        raise CoreError(409, "CONFLICT", f"CRE export is blocked: {', '.join(codes)}")
    built = build_workbook(profile, resolution.rows)
    return CreWorkbook(
        content=built.content,
        media_type=XLSX_MEDIA_TYPE,
        filename=f"cre-{spine_id}-v{version['version_number']}.xlsx",
        row_count=len(resolution.rows),
        output_sha256=built.output_sha256,
        content_sha256=built.content_sha256,
        warnings=resolution.warnings,
    )


__all__ = ["CRE_PROFILE_ID", "CreWorkbook", "build_cre_workbook", "load_profile"]
