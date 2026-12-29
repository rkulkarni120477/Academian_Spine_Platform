"""CRE 233-column workbook export endpoint. Requires an authenticated principal in the tenant.

Exposed as ``router``; the lead registers it in ``app/main.py``.
"""

from __future__ import annotations

import uuid
from typing import NoReturn

from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import DbSession, Principal_
from app.services.export import cre
from app.services.spine import authoring
from app.services.spine.authoring import (
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    SpineError,
)

router = APIRouter(prefix="/api/v1/spines", tags=["export"])


def _http(exc: SpineError) -> NoReturn:
    mapping: dict[type[SpineError], int] = {
        NotFoundError: status.HTTP_404_NOT_FOUND,
        ForbiddenError: status.HTTP_403_FORBIDDEN,
        ConflictError: status.HTTP_409_CONFLICT,
        InvalidInputError: status.HTTP_422_UNPROCESSABLE_ENTITY,
    }
    code = mapping.get(type(exc), status.HTTP_400_BAD_REQUEST)
    # Messages are fixed, safe strings written by the service layer.
    raise HTTPException(status_code=code, detail=str(exc)) from exc


@router.get("/{spine_id}/versions/{version_id}/cre-export")
def export_cre(
    spine_id: uuid.UUID, version_id: uuid.UUID, principal: Principal_, db: DbSession
) -> Response:
    try:
        spine = authoring.get_spine(db, principal, spine_id)
        version = authoring.get_version(db, principal, spine, version_id)
        workbook = cre.build_cre_workbook(db, principal, spine, version)
    except SpineError as exc:
        _http(exc)
    headers = {
        "Content-Disposition": f'attachment; filename="{workbook.filename}"',
        "X-Content-SHA256": workbook.content_sha256,
        "X-CRE-Row-Count": str(workbook.row_count),
        # Warning codes only; messages stay server-side in the logs.
        "X-CRE-Warning-Codes": ",".join(sorted({w["code"] for w in workbook.warnings})),
    }
    return Response(content=workbook.content, media_type=workbook.media_type, headers=headers)
