"""Enrichment lifecycle: request a run, execute it, and persist a new DRAFT version.

Guarantees:

- The source version is never modified. The result is a NEW DRAFT version with the source as
  its parent. Approved and published versions are read, never written.
- A run is refused while the source version has any APPROVED concept or alignment on its rows.
  Copying rows into a new version would leave those approved mappings behind on the old version,
  so the run stops instead of discarding them.
- Candidates come only from ACTIVE catalog versions the requester named. Proposed values are
  catalog refs copied verbatim. No identifier is minted.
- Only empty enrichable cells are filled.
- Failures store a fixed error code only.
"""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.enrichment_graph import ENRICHABLE_FIELDS, Candidate, run_enrichment
from app.db.models import AuditEvent, MembershipRole, Spine, SpineRow, SpineVersion, VersionStatus
from app.db.session import set_tenant_context
from app.services.enrichment.models import EnrichmentRun, RunStatus
from app.services.identity import Principal
from app.services.llm.provider import ChatProvider
from app.services.spine import authoring
from app.services.spine.authoring import ConflictError, InvalidInputError, NotFoundError
from app.services.spine.contract import FIELD_TO_HEADER
from app.services.usmo.models import Alignment, CatalogItem, CatalogVersion, Concept

# Upper bound on candidate items per run. A larger catalog selection is refused, not truncated.
MAX_CANDIDATES = 500
ACTIVE = "ACTIVE"
APPROVED = "APPROVED"


def _audit(db: Session, run: EnrichmentRun, action: str, detail: str) -> None:
    db.add(
        AuditEvent(
            id=uuid.uuid4(),
            tenant_id=run.tenant_id,
            actor_user_id=run.requested_by,
            action=action,
            entity_type="enrichment_run",
            entity_id=run.id,
            detail=detail,
        )
    )


def assert_no_approved_mappings(db: Session, version_id: uuid.UUID) -> None:
    """Refuse when any row of the version carries an APPROVED concept or alignment."""
    approved_concept = db.scalar(
        select(func.count(Concept.id))
        .join(SpineRow, SpineRow.id == Concept.spine_row_id)
        .where(SpineRow.version_id == version_id, Concept.status == APPROVED)
    )
    approved_alignment = db.scalar(
        select(func.count(Alignment.id))
        .join(Concept, Concept.id == Alignment.concept_id)
        .join(SpineRow, SpineRow.id == Concept.spine_row_id)
        .where(SpineRow.version_id == version_id, Alignment.status == APPROVED)
    )
    if (approved_concept or 0) + (approved_alignment or 0) > 0:
        raise ConflictError(
            "source version has approved CRE mappings; enrichment would leave them behind"
        )


def parse_bindings(raw: Sequence[dict[str, Any]]) -> list[tuple[uuid.UUID, str]]:
    """Validate ``[{"catalog_version_id", "field"}]``. Only enrichable fields are accepted."""
    if not raw:
        raise InvalidInputError("at least one catalog binding is required")
    bindings: list[tuple[uuid.UUID, str]] = []
    for entry in raw:
        field = entry.get("field")
        if field not in ENRICHABLE_FIELDS:
            raise InvalidInputError("field cannot be enriched")
        try:
            catalog_version_id = uuid.UUID(str(entry.get("catalog_version_id")))
        except ValueError as exc:
            raise InvalidInputError("catalog_version_id is not a valid id") from exc
        bindings.append((catalog_version_id, str(field)))
    return bindings


def _require_active_catalogs(db: Session, bindings: Sequence[tuple[uuid.UUID, str]]) -> None:
    for catalog_version_id, _field in bindings:
        status = db.scalar(
            select(CatalogVersion.status).where(CatalogVersion.id == catalog_version_id)
        )
        if status is None:
            raise NotFoundError("not found")
        if status != ACTIVE:
            raise ConflictError("catalog version is not ACTIVE")


def request_run(
    db: Session,
    principal: Principal,
    spine_id: uuid.UUID,
    source_version_id: uuid.UUID,
    raw_bindings: Sequence[dict[str, Any]],
) -> EnrichmentRun:
    set_tenant_context(db, principal.tenant.id)
    spine = authoring.get_spine(db, principal, spine_id)
    authoring.require_writer(principal, spine)
    source = authoring.get_version(db, principal, spine, source_version_id)
    if source.status == VersionStatus.GENERATING:
        raise ConflictError("version is still generating")
    assert_no_approved_mappings(db, source.id)
    bindings = parse_bindings(raw_bindings)
    _require_active_catalogs(db, bindings)

    run = EnrichmentRun(
        id=uuid.uuid4(),
        tenant_id=principal.tenant.id,
        spine_id=spine.id,
        source_version_id=source.id,
        requested_by=principal.user.id,
        bindings_json=json.dumps(
            [{"catalog_version_id": str(cv), "field": field} for cv, field in bindings],
            sort_keys=True,
        ),
        status=RunStatus.QUEUED,
    )
    db.add(run)
    _audit(db, run, "enrichment_request", "queued")
    db.commit()
    return run


def get_run(db: Session, principal: Principal, run_id: uuid.UUID) -> EnrichmentRun:
    set_tenant_context(db, principal.tenant.id)
    authoring.require_reader(principal)
    run = db.scalar(select(EnrichmentRun).where(EnrichmentRun.id == run_id))
    if run is None:
        raise NotFoundError("not found")
    # Visible to its requester and to admins only, as with generation jobs.
    is_admin = principal.membership.role == MembershipRole.ADMIN
    if run.requested_by != principal.user.id and not is_admin:
        raise NotFoundError("not found")
    return run


def _fail(db: Session, run: EnrichmentRun, code: str) -> EnrichmentRun:
    run.status = RunStatus.FAILED
    run.error_code = code
    run.finished_at = datetime.now(UTC)
    _audit(db, run, "enrichment_failed", code)
    db.commit()
    return run


def _candidates(db: Session, bindings: Sequence[tuple[uuid.UUID, str]]) -> list[Candidate] | str:
    """Items of the bound ACTIVE catalogs, tagged with the field each may fill.

    Returns an error code string instead when the candidates cannot be used.
    """
    candidates: list[Candidate] = []
    for catalog_version_id, field in bindings:
        status = db.scalar(
            select(CatalogVersion.status).where(CatalogVersion.id == catalog_version_id)
        )
        if status != ACTIVE:
            return "catalog_not_active"
        items = db.scalars(
            select(CatalogItem).where(CatalogItem.catalog_version_id == catalog_version_id)
        ).all()
        candidates.extend({"field": field, "ref": i.external_id, "title": i.title} for i in items)
    if not candidates:
        return "no_candidates"
    if len(candidates) > MAX_CANDIDATES:
        return "too_many_candidates"
    return candidates


def _next_version_number(db: Session, spine_id: uuid.UUID) -> int:
    db.execute(select(Spine.id).where(Spine.id == spine_id).with_for_update())
    current = db.scalar(
        select(func.coalesce(func.max(SpineVersion.version_number), 0)).where(
            SpineVersion.spine_id == spine_id
        )
    )
    return int(current or 0) + 1


def process_run(db: Session, run_id: uuid.UUID, provider: ChatProvider) -> EnrichmentRun:
    """Execute a queued run. A run that is not QUEUED is returned unchanged (idempotent)."""
    run = db.scalar(select(EnrichmentRun).where(EnrichmentRun.id == run_id).with_for_update())
    if run is None:
        raise LookupError("run not found")
    set_tenant_context(db, run.tenant_id)
    if run.status != RunStatus.QUEUED:
        db.rollback()
        return run

    run.status = RunStatus.RUNNING
    run.started_at = datetime.now(UTC)
    run.step = "load"
    db.commit()
    set_tenant_context(db, run.tenant_id)

    source = db.scalar(select(SpineVersion).where(SpineVersion.id == run.source_version_id))
    if source is None:
        return _fail(db, run, "inputs_missing")
    try:
        assert_no_approved_mappings(db, source.id)
    except ConflictError:
        return _fail(db, run, "approved_mappings_present")

    raw_bindings = json.loads(run.bindings_json)
    bindings = [(uuid.UUID(b["catalog_version_id"]), b["field"]) for b in raw_bindings]
    gathered = _candidates(db, bindings)
    if isinstance(gathered, str):
        return _fail(db, run, gathered)

    source_rows = list(
        db.scalars(
            select(SpineRow).where(SpineRow.version_id == source.id).order_by(SpineRow.position)
        ).all()
    )
    if not source_rows:
        return _fail(db, run, "no_rows")
    row_dicts = [{name: getattr(r, name) for name in FIELD_TO_HEADER} for r in source_rows]

    run.step = "match"
    db.commit()
    set_tenant_context(db, run.tenant_id)
    try:
        state = run_enrichment(provider, row_dicts, gathered, raw_output=run.checkpoint_json)
    except Exception as exc:
        logging.getLogger(__name__).warning("enrichment graph failed: %s", type(exc).__name__)
        return _fail(db, run, "enrichment_error")

    raw_reply = state.get("raw_output")
    if raw_reply:
        run.checkpoint_json = raw_reply
    run.step = "persist"
    db.commit()
    set_tenant_context(db, run.tenant_id)

    assignments = state.get("assignments", [])
    dropped = state.get("dropped", [])
    if not assignments:
        run.status = RunStatus.SUCCEEDED
        run.finished_at = datetime.now(UTC)
        _audit(db, run, "enrichment_succeeded", f"proposed=0 dropped={len(dropped)}")
        db.commit()
        return run

    result = _write_draft(db, run, source, source_rows, assignments)
    run.result_version_id = result.id
    run.status = RunStatus.SUCCEEDED
    run.finished_at = datetime.now(UTC)
    _audit(
        db,
        run,
        "enrichment_succeeded",
        f"proposed={len(assignments)} dropped={len(dropped)}",
    )
    db.commit()
    return run


def _write_draft(
    db: Session,
    run: EnrichmentRun,
    source: SpineVersion,
    source_rows: Sequence[SpineRow],
    assignments: Sequence[dict[str, Any]],
) -> SpineVersion:
    """Copy the source rows into a NEW DRAFT version and fill the proposed empty cells."""
    by_position: dict[tuple[int, str], str] = {
        (int(a["row"]), str(a["field"])): str(a["value"]) for a in assignments
    }
    spine_id = source.spine_id
    version = SpineVersion(
        id=uuid.uuid4(),
        tenant_id=run.tenant_id,
        spine_id=spine_id,
        version_number=_next_version_number(db, spine_id),
        status=VersionStatus.DRAFT,
        parent_version_id=source.id,
        created_by=run.requested_by,
    )
    db.add(version)
    db.flush()
    for number, row in enumerate(source_rows, start=1):
        values: dict[str, str] = {name: getattr(row, name) for name in FIELD_TO_HEADER}
        for name in ENRICHABLE_FIELDS:
            proposed = by_position.get((number, name))
            if proposed is not None:
                values[name] = proposed
        db.add(
            SpineRow(
                id=uuid.uuid4(),
                tenant_id=run.tenant_id,
                version_id=version.id,
                position=row.position,
                content_revision=1,
                **values,
            )
        )
    return version


def process_next(db: Session, tenant_id: uuid.UUID, provider: ChatProvider) -> uuid.UUID | None:
    """Claim and run the oldest queued run for a tenant. Returns the run id, or None."""
    set_tenant_context(db, tenant_id)
    run_id = db.scalar(
        select(EnrichmentRun.id)
        .where(EnrichmentRun.status == RunStatus.QUEUED)
        .order_by(EnrichmentRun.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if run_id is None:
        db.rollback()
        return None
    process_run(db, run_id, provider)
    return run_id
