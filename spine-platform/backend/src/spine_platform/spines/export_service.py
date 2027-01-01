"""Read-side Spine export: reference read authorization plus the national CSV (Phase E slice 2).

Authorization mirrors the reference SpineService: spines.read capability (checked by the route),
then the role rule. ADMIN reads everything; VIEWER reads only PUBLISHED spines; CREATOR reads own
spines; SME_REVIEWER reads non-draft spines that are assigned to them or that they reviewed.
Other roles are denied. Cross-tenant spines are invisible under forced RLS and return not-found.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.export.national import NATIONAL_FIELDS, build_national_csv, row_values

LEGACY_PROFILE = "legacy-v1"


class ExportError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


@dataclass(frozen=True)
class CsvExport:
    content: bytes
    filename: str


@dataclass(frozen=True)
class Actor:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    role: str
    roles: frozenset[str] = None

    def __post_init__(self):
        if self.roles is None:
            object.__setattr__(self, "roles", frozenset({self.role}))


def can_read_spine(session, actor: Actor, spine: dict) -> bool:
    if "ADMIN" in actor.roles:
        return True
    if "VIEWER" in actor.roles:
        return spine["status"] == "PUBLISHED"
    if "CREATOR" in actor.roles:
        return spine["created_by"] == actor.user_id
    if "SME_REVIEWER" in actor.roles:
        if spine["status"] == "DRAFT":
            return False
        if spine["assigned_sme_id"] == actor.user_id:
            return True
        reviewed = session.execute(
            sa.text(
                "SELECT 1 FROM reviews WHERE spine_id = :spine AND reviewer_id = :user LIMIT 1"
            ),
            {"spine": spine["id"], "user": actor.user_id},
        ).scalar_one_or_none()
        return reviewed is not None
    return False


def export_national_csv(engine: Engine, actor: Actor, spine_id: uuid.UUID) -> CsvExport:
    with (
        TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id)) as session,
        session.begin(),
    ):
        spine = (
            session.execute(
                sa.text(
                    "SELECT id, status, created_by, assigned_sme_id, current_version_id, "
                    "output_profile FROM spines WHERE id = :id"
                ),
                {"id": spine_id},
            )
            .mappings()
            .one_or_none()
        )
        if spine is None:
            raise ExportError(404, "NOT_FOUND", "Spine not found")
        spine = dict(spine)
        if not can_read_spine(session, actor, spine):
            raise ExportError(403, "FORBIDDEN", "Not allowed to access this Spine")
        if spine["current_version_id"] is None:
            raise ExportError(409, "EXPORT_NOT_ELIGIBLE", "Spine has no current version to export")
        if spine["output_profile"] != LEGACY_PROFILE:
            raise ExportError(409, "EXPORT_NOT_PORTED", "This output profile is not yet ported")

        version = (
            session.execute(
                sa.text("SELECT version_number FROM spine_versions WHERE id = :id"),
                {"id": spine["current_version_id"]},
            )
            .mappings()
            .one()
        )
        rows = (
            session.execute(
                sa.text(
                    "SELECT "
                    + ", ".join(NATIONAL_FIELDS)
                    + ", k12_fields FROM spine_rows WHERE spine_version_id = :version "
                    "ORDER BY row_order ASC"
                ),
                {"version": spine["current_version_id"]},
            )
            .mappings()
            .all()
        )
        if any(row["k12_fields"] is not None for row in rows):
            raise ExportError(409, "EXPORT_NOT_PORTED", "K-12 rows are not yet ported")

    content = build_national_csv([row_values(dict(row)) for row in rows])
    filename = f"spine-{spine_id}-v{int(version['version_number'])}.csv"
    return CsvExport(content=content, filename=filename)
