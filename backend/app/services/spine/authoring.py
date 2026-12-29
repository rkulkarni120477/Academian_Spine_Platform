"""Spine authoring: create, read, row edits with revision checks, clone, and validation.

Rules enforced here, not in the routes:

- Only an ADMIN, or the CREATOR who owns the Spine, may write.
- A version is writable only while DRAFT, GENERATED, or CHANGES_REQUESTED.
  Approved, published, in-review, and generating versions are never mutated.
- Every row write must present the ``content_revision`` it read. A stale revision is a conflict.
- Cloning copies rows into a new DRAFT and records the source as its parent.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import MembershipRole, Spine, SpineRow, SpineVersion, VersionStatus
from app.db.session import set_tenant_context
from app.services.identity import Principal
from app.services.spine.contract import (
    FIELD_TO_HEADER,
    HEADER_TO_FIELD,
    ContractViolation,
    MechanicalReport,
    mechanical_check,
    validate_field_write,
)

WRITABLE_STATUSES: frozenset[VersionStatus] = frozenset(
    {VersionStatus.DRAFT, VersionStatus.GENERATED, VersionStatus.CHANGES_REQUESTED}
)
WRITER_ROLES: frozenset[MembershipRole] = frozenset({MembershipRole.CREATOR, MembershipRole.ADMIN})
READER_ROLES: frozenset[MembershipRole] = frozenset(
    {
        MembershipRole.CREATOR,
        MembershipRole.ADMIN,
        MembershipRole.SME_REVIEWER,
        MembershipRole.VIEWER,
    }
)
# Non-viewer roles may see drafts and review material; viewers see only published content.
DRAFT_READER_ROLES: frozenset[MembershipRole] = frozenset(
    {MembershipRole.CREATOR, MembershipRole.ADMIN, MembershipRole.SME_REVIEWER}
)


class SpineError(Exception):
    """Base class. Subclasses map to HTTP status codes in the routes."""


class NotFoundError(SpineError):
    pass


class ForbiddenError(SpineError):
    pass


class ConflictError(SpineError):
    pass


class InvalidInputError(SpineError):
    pass


@dataclass(frozen=True)
class RowView:
    id: uuid.UUID
    position: int
    content_revision: int
    fields: dict[str, str]


def require_reader(principal: Principal) -> None:
    if principal.membership.role not in READER_ROLES:
        raise ForbiddenError("forbidden")


def require_writer(principal: Principal, spine: Spine) -> None:
    role = principal.membership.role
    if role == MembershipRole.ADMIN:
        return
    if role == MembershipRole.CREATOR and spine.created_by == principal.user.id:
        return
    raise ForbiddenError("forbidden")


def _is_viewer(principal: Principal) -> bool:
    return principal.membership.role not in DRAFT_READER_ROLES


def _require_writable(version: SpineVersion) -> None:
    if version.status not in WRITABLE_STATUSES:
        raise ConflictError("version is not editable in its current status")


def _tenant(principal: Principal) -> uuid.UUID:
    return principal.tenant.id


def _ensure_context(db: Session, principal: Principal) -> None:
    set_tenant_context(db, _tenant(principal))


def get_spine(db: Session, principal: Principal, spine_id: uuid.UUID) -> Spine:
    require_reader(principal)
    _ensure_context(db, principal)
    spine = db.scalar(select(Spine).where(Spine.id == spine_id))
    if spine is None:
        raise NotFoundError("not found")
    if _is_viewer(principal) and not _has_published(db, spine.id):
        raise NotFoundError("not found")
    return spine


def _has_published(db: Session, spine_id: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(SpineVersion.id).where(
                SpineVersion.spine_id == spine_id,
                SpineVersion.status == VersionStatus.PUBLISHED,
            )
        )
        is not None
    )


def list_spines(db: Session, principal: Principal) -> list[Spine]:
    require_reader(principal)
    _ensure_context(db, principal)
    spines = list(db.scalars(select(Spine).order_by(Spine.created_at.desc())).all())
    if _is_viewer(principal):
        spines = [s for s in spines if _has_published(db, s.id)]
    return spines


def create_spine(db: Session, principal: Principal, title: str) -> tuple[Spine, SpineVersion]:
    role = principal.membership.role
    if role not in WRITER_ROLES:
        raise ForbiddenError("forbidden")
    _ensure_context(db, principal)
    clean_title = title.strip()
    if not clean_title or len(clean_title) > 255:
        raise InvalidInputError("title must be 1 to 255 characters")

    spine = Spine(
        id=uuid.uuid4(),
        tenant_id=_tenant(principal),
        title=clean_title,
        created_by=principal.user.id,
    )
    version = SpineVersion(
        id=uuid.uuid4(),
        tenant_id=_tenant(principal),
        spine_id=spine.id,
        version_number=1,
        status=VersionStatus.DRAFT,
        created_by=principal.user.id,
    )
    db.add_all([spine, version])
    db.commit()
    return spine, version


def list_versions(db: Session, principal: Principal, spine: Spine) -> list[SpineVersion]:
    require_reader(principal)
    _ensure_context(db, principal)
    statement = select(SpineVersion).where(SpineVersion.spine_id == spine.id)
    if _is_viewer(principal):
        statement = statement.where(SpineVersion.status == VersionStatus.PUBLISHED)
    return list(db.scalars(statement.order_by(SpineVersion.version_number)).all())


def get_version(
    db: Session, principal: Principal, spine: Spine, version_id: uuid.UUID
) -> SpineVersion:
    require_reader(principal)
    _ensure_context(db, principal)
    version = db.scalar(
        select(SpineVersion).where(SpineVersion.id == version_id, SpineVersion.spine_id == spine.id)
    )
    if version is None:
        raise NotFoundError("not found")
    return version


def list_rows(db: Session, principal: Principal, version: SpineVersion) -> list[RowView]:
    require_reader(principal)
    _ensure_context(db, principal)
    rows = db.scalars(
        select(SpineRow).where(SpineRow.version_id == version.id).order_by(SpineRow.position)
    ).all()
    return [_view(row) for row in rows]


def _view(row: SpineRow) -> RowView:
    return RowView(
        id=row.id,
        position=row.position,
        content_revision=row.content_revision,
        fields={header: getattr(row, field_name) for header, field_name in HEADER_TO_FIELD.items()},
    )


def _to_field_values(headers: Mapping[str, str]) -> dict[str, str]:
    """Translate CSV-header keys to column names and validate each value."""
    values: dict[str, str] = {}
    for header, raw in headers.items():
        if header not in HEADER_TO_FIELD:
            raise InvalidInputError(f"unknown column '{header}'")
        try:
            values[HEADER_TO_FIELD[header]] = validate_field_write(HEADER_TO_FIELD[header], raw)
        except ContractViolation as exc:
            raise InvalidInputError(str(exc)) from exc
    return values


def add_row(
    db: Session,
    principal: Principal,
    spine: Spine,
    version: SpineVersion,
    headers: Mapping[str, str],
) -> RowView:
    require_writer(principal, spine)
    _require_writable(version)
    _ensure_context(db, principal)
    values = _to_field_values(headers)
    course_id = values.get("course_id_national", "").strip()
    if not course_id:
        raise InvalidInputError("Course_ID_National is required")

    position = db.scalar(
        select(func.coalesce(func.max(SpineRow.position), 0)).where(
            SpineRow.version_id == version.id
        )
    )
    row = SpineRow(
        id=uuid.uuid4(),
        tenant_id=_tenant(principal),
        version_id=version.id,
        position=int(position or 0) + 1,
        content_revision=1,
        **values,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Course_ID_National already exists in this version") from exc
    return _view(row)


def update_row(
    db: Session,
    principal: Principal,
    spine: Spine,
    version: SpineVersion,
    row_id: uuid.UUID,
    *,
    expected_revision: int,
    changes: Mapping[str, str],
) -> RowView:
    require_writer(principal, spine)
    _require_writable(version)
    _ensure_context(db, principal)

    row = db.scalar(
        select(SpineRow)
        .where(SpineRow.id == row_id, SpineRow.version_id == version.id)
        .with_for_update()
    )
    if row is None:
        raise NotFoundError("not found")
    if row.content_revision != expected_revision:
        raise ConflictError("row changed since it was read; reload and retry")

    values = _to_field_values(changes)
    if "course_id_national" in values and not values["course_id_national"]:
        raise InvalidInputError("Course_ID_National cannot be empty")
    for name, value in values.items():
        setattr(row, name, value)
    row.content_revision += 1

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Course_ID_National already exists in this version") from exc
    return _view(row)


def clone_version(
    db: Session, principal: Principal, spine: Spine, source: SpineVersion
) -> SpineVersion:
    """Copy a version's rows into a new DRAFT. The source is never modified."""
    require_writer(principal, spine)
    _ensure_context(db, principal)
    # Serialize version numbering per Spine.
    db.execute(select(Spine.id).where(Spine.id == spine.id).with_for_update())
    next_number = db.scalar(
        select(func.coalesce(func.max(SpineVersion.version_number), 0)).where(
            SpineVersion.spine_id == spine.id
        )
    )
    clone = SpineVersion(
        id=uuid.uuid4(),
        tenant_id=_tenant(principal),
        spine_id=spine.id,
        version_number=int(next_number or 0) + 1,
        status=VersionStatus.DRAFT,
        parent_version_id=source.id,
        created_by=principal.user.id,
    )
    db.add(clone)
    db.flush()

    source_rows = db.scalars(select(SpineRow).where(SpineRow.version_id == source.id)).all()
    for row in source_rows:
        copy = SpineRow(
            id=uuid.uuid4(),
            tenant_id=_tenant(principal),
            version_id=clone.id,
            position=row.position,
            content_revision=1,
            **{name: getattr(row, name) for name in FIELD_TO_HEADER},
        )
        db.add(copy)
    db.commit()
    return clone


def validate_version(db: Session, principal: Principal, version: SpineVersion) -> MechanicalReport:
    require_reader(principal)
    if _is_viewer(principal):
        raise ForbiddenError("forbidden")
    _ensure_context(db, principal)
    rows = db.scalars(
        select(SpineRow).where(SpineRow.version_id == version.id).order_by(SpineRow.position)
    ).all()
    dicts = [{name: getattr(row, name) for name in FIELD_TO_HEADER} for row in rows]
    return mechanical_check(dicts)
