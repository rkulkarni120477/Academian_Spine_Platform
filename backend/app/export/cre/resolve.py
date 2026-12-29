"""Logical-value resolution for the CRE workbook (no database access).

The CRE workbook is one row per USMO. The platform does not yet hold the
authorities the CRE columns are drawn from (USMO registry, K12 subject taxonomy,
versioned catalogs, and approved concept alignments), so every profile field
resolves to blank and the omission is reported as a warning. Nothing is
inferred from national Spine columns, and no identifier or URI is minted.

When those authorities are ported, populate ``_row_values`` from them. The
builder writes exactly what this module returns.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.export.cre.profile import UNRESOLVED_ROLE, ExportProfile

CELL_LIMIT = 32_767

# Warning codes returned to the caller. Each names a profile group whose
# authority the platform does not hold yet.
WARN_AUTHORITY_UNAVAILABLE = "CRE_AUTHORITY_UNAVAILABLE"
WARN_FIELD_UNRESOLVED = "CRE_FIELD_UNRESOLVED"
# Blocking: no row has any populated value, so the builder would drop every row.
BLOCK_NO_VALUES = "CRE_NO_AUTHORITY_VALUES"


@dataclass
class ResolvedRow:
    """One CRE row: a source identifier and its logical values keyed ``<group_key>.<field>``."""

    source_id: uuid.UUID
    values: dict[str, str]


@dataclass
class Resolution:
    rows: list[ResolvedRow]
    warnings: list[dict[str, Any]] = field(default_factory=list)
    blocking: list[dict[str, Any]] = field(default_factory=list)


def _row_values(profile: ExportProfile, spine_row: Mapping[str, str]) -> dict[str, str]:  # noqa: ARG001
    """Return logical values for one persisted spine row.

    No CRE field has an authoritative source in the platform yet, so nothing is
    populated. Adding a source means returning values here, never inventing them.
    """
    return {}


def _groups_needing_authority(profile: ExportProfile) -> list[str]:
    return [g.group_key for g in profile.groups]


def resolve_rows(
    profile: ExportProfile, spine_rows: Sequence[Mapping[str, str]], source_ids: Sequence[uuid.UUID]
) -> Resolution:
    """Resolve every persisted row in order. Pure: reads nothing but its arguments."""
    if len(spine_rows) != len(source_ids):
        raise ValueError("spine_rows and source_ids must align one to one")
    result = Resolution(rows=[])
    for source_id, spine_row in zip(source_ids, spine_rows, strict=True):
        values = _row_values(profile, spine_row)
        for ref, value in sorted(values.items()):
            if len(value) > CELL_LIMIT:
                result.blocking.append(
                    {
                        "code": "CELL_TOO_LONG",
                        "message": f"{ref} exceeds {CELL_LIMIT} characters",
                        "details": {"source_id": str(source_id), "field": ref},
                    }
                )
        result.rows.append(ResolvedRow(source_id=source_id, values=values))

    if spine_rows and not any(r.values for r in result.rows):
        result.blocking.append(
            {
                "code": BLOCK_NO_VALUES,
                "message": "no CRE authority data is available for this version",
                "details": {"rows": len(spine_rows)},
            }
        )
    if spine_rows:
        for group_key in _groups_needing_authority(profile):
            result.warnings.append(
                {
                    "code": WARN_AUTHORITY_UNAVAILABLE,
                    "message": f"{group_key} has no authoritative source yet; cells are left blank",
                    "details": {"group_key": group_key, "rows": len(spine_rows)},
                }
            )
    for group in profile.groups:
        for mapping in group.fields:
            if mapping.field_role == UNRESOLVED_ROLE:
                result.warnings.append(
                    {
                        "code": WARN_FIELD_UNRESOLVED,
                        "message": f"{mapping.key} is unresolved and is never written",
                        "details": {"field": mapping.key, "decision_ref": mapping.decision_ref},
                    }
                )
    result.warnings.sort(key=lambda w: (w["code"], w["message"]))
    return result
