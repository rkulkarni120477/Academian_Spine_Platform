"""Read models for MCP clients. Same visibility rules as the REST API, mapped to scope.

- ``read`` scope sees the same data as a VIEWER: PUBLISHED versions only.
- ``write`` scope sees versions the way an ADMIN does, so it can name the draft rows it
  proposes to change. Reads never change state, and writes still need a human approval.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Spine, SpineRow, SpineVersion, VersionStatus
from app.db.session import set_tenant_context
from app.services.mcp.errors import McpNotFound
from app.services.mcp.models import McpClient
from app.services.spine.contract import FIELD_TO_HEADER


def _visible_statuses(client: McpClient) -> frozenset[VersionStatus] | None:
    """None means every status is visible."""
    if client.scope == "write":
        return None
    return frozenset({VersionStatus.PUBLISHED})


def list_spines(db: Session, client: McpClient) -> list[dict[str, Any]]:
    set_tenant_context(db, client.tenant_id)
    allowed = _visible_statuses(client)
    out: list[dict[str, Any]] = []
    for spine in db.scalars(select(Spine).order_by(Spine.created_at)).all():
        versions = db.scalars(
            select(SpineVersion)
            .where(SpineVersion.spine_id == spine.id)
            .order_by(SpineVersion.version_number)
        ).all()
        visible = [v for v in versions if allowed is None or v.status in allowed]
        if not visible:
            continue
        out.append(
            {
                "spine_id": str(spine.id),
                "title": spine.title,
                "versions": [
                    {
                        "version_id": str(v.id),
                        "version_number": v.version_number,
                        "status": v.status.value,
                    }
                    for v in visible
                ],
            }
        )
    return out


def get_rows(
    db: Session, client: McpClient, spine_id: uuid.UUID, version_id: uuid.UUID | None
) -> dict[str, Any]:
    """Rows of one version. With no version id, returns the published version."""
    set_tenant_context(db, client.tenant_id)
    spine = db.scalar(select(Spine).where(Spine.id == spine_id))
    if spine is None:
        raise McpNotFound("not found")

    allowed = _visible_statuses(client)
    if version_id is None:
        version = db.scalar(
            select(SpineVersion).where(
                SpineVersion.spine_id == spine.id,
                SpineVersion.status == VersionStatus.PUBLISHED,
            )
        )
    else:
        version = db.scalar(
            select(SpineVersion).where(
                SpineVersion.id == version_id, SpineVersion.spine_id == spine.id
            )
        )
    if version is None or (allowed is not None and version.status not in allowed):
        raise McpNotFound("not found")

    rows = db.scalars(
        select(SpineRow).where(SpineRow.version_id == version.id).order_by(SpineRow.position)
    ).all()
    return {
        "spine_id": str(spine.id),
        "version_id": str(version.id),
        "version_status": version.status.value,
        "rows": [
            {
                "row_id": str(row.id),
                "position": row.position,
                "content_revision": row.content_revision,
                "fields": {
                    header: getattr(row, field) for field, header in FIELD_TO_HEADER.items()
                },
            }
            for row in rows
        ],
    }
