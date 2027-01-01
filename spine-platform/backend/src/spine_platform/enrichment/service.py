"""Enrichment (Phase E): request (API), worker run, and job read.

Ported from the reference app/services/enrichment/service.py with these changes:

- The reference copies the source version into a NEW DRAFT. The target never writes spine
  content from an agent. A run records one UPDATE_ROWS proposal per row through
  agents/governance.propose. A human must approve each proposal, and commit_approved() is the
  only path to a change. Approved and published versions are refused at request and at run.
- Candidates come only from ACTIVE catalogue versions the requester named. Refs are copied
  verbatim from tenant_catalog_items. No identifier is minted.
- Only empty enrichable cells are proposed.
- Failures store a fixed code only. Provider text is never persisted.
- The reference's approved-CRE-mapping refusal is not ported. Nothing is copied into a new
  version here, so no mapping can be left behind.
"""

from __future__ import annotations

import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.agents import governance
from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.enrichment.graph import ENRICHABLE_FIELDS, Candidate, run_enrichment
from spine_platform.generation.pipeline import ChatProvider
from spine_platform.jobs import queue
from spine_platform.jobs.queue import ClaimedJob
from spine_platform.spines import library as spine_library
from spine_platform.spines.core import CoreActor, CoreError

JOB_KIND = "ENRICH_SPINE"
AGENT_NAME = "enrichment"
PROPOSAL_ACTION = "UPDATE_ROWS"
MAX_CANDIDATES = 500  # mirrors the reference; a larger selection is refused, not truncated
MAX_BINDINGS = 8  # mirrors the reference request limit
ACTIVE = "ACTIVE"
EDITABLE = ("DRAFT", "GENERATED", "CHANGES_REQUESTED")
_WRITER_ROLES = frozenset({"CREATOR", "ADMIN"})


class EnrichmentInputsMissing(RuntimeError):
    """Version, rows or catalogue no longer exist when the worker runs. Safe to show."""


class EnrichmentNotEditable(RuntimeError):
    """The version left an editable status before the worker ran. Safe to show."""


class NoCandidates(RuntimeError):
    """The bound catalogues hold no usable items. Safe to show."""


def _session(engine: Engine, tenant_id: uuid.UUID, user_id: uuid.UUID) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(tenant_id, user_id))


def _parse_bindings(raw: Any) -> list[dict[str, str]]:
    """Validate ``[{"catalog_version_id", "field"}]``. Only enrichable fields are accepted."""
    if not isinstance(raw, list) or not raw or len(raw) > MAX_BINDINGS:
        raise CoreError(422, "INVALID_INPUT", "bindings must hold 1 to 8 catalogue bindings")
    bindings: list[dict[str, str]] = []
    for entry in raw:
        if not isinstance(entry, dict):
            raise CoreError(422, "INVALID_INPUT", "each binding must be an object")
        field = entry.get("field")
        if field not in ENRICHABLE_FIELDS:
            raise CoreError(422, "INVALID_INPUT", "field cannot be enriched")
        try:
            catalog_version_id = str(uuid.UUID(str(entry.get("catalog_version_id"))))
        except ValueError as exc:
            raise CoreError(422, "INVALID_INPUT", "catalog_version_id is not a valid id") from exc
        bindings.append({"catalog_version_id": catalog_version_id, "field": str(field)})
    return bindings


def request_enrichment(
    engine: Engine, actor: CoreActor, spine_id: uuid.UUID, payload_fields: dict[str, Any]
) -> dict[str, Any]:
    """Queue an enrichment run. Writers only. Queues; never writes spine content."""
    if not actor.roles.intersection(_WRITER_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    spine_library.require_spine_writer(engine, actor, spine_id)
    try:
        version_id = uuid.UUID(str(payload_fields.get("version_id")))
    except ValueError as exc:
        raise CoreError(422, "INVALID_INPUT", "version_id is not a valid id") from exc
    bindings = _parse_bindings(payload_fields.get("bindings"))
    with _session(engine, actor.tenant_id, actor.user_id) as session, session.begin():
        status = session.execute(
            sa.text("SELECT status::text FROM spine_versions WHERE id = :v AND spine_id = :s"),
            {"v": version_id, "s": spine_id},
        ).scalar()
        if status is None:
            raise CoreError(404, "NOT_FOUND", "not found")
        if status not in EDITABLE:
            raise CoreError(409, "CONFLICT", "version is not editable in its current status")
        for binding in bindings:
            catalog_status = session.execute(
                sa.text("SELECT status FROM tenant_catalog_versions WHERE id = :id"),
                {"id": binding["catalog_version_id"]},
            ).scalar()
            if catalog_status is None:
                raise CoreError(404, "NOT_FOUND", "not found")
            if catalog_status != ACTIVE:
                raise CoreError(409, "CONFLICT", "catalogue version is not ACTIVE")
        job_id = queue.enqueue(
            session,
            kind=JOB_KIND,
            payload={
                "spine_id": str(spine_id),
                "version_id": str(version_id),
                "bindings": bindings,
                "requested_by": str(actor.user_id),
            },
            idempotency_key=f"enrich:{uuid.uuid4()}",
        )
    return {"job_id": str(job_id), "status": "QUEUED"}


def read_enrichment_job(engine: Engine, actor: CoreActor, job_id: uuid.UUID) -> dict[str, Any]:
    """Visible to the requester and ADMIN only. Other tenants and users get 404."""
    job = queue.read_job(engine, actor.tenant_id, job_id)
    if job is None or job["kind"] != JOB_KIND:
        raise CoreError(404, "NOT_FOUND", "not found")
    requested_by = (job["payload"] or {}).get("requested_by")
    if requested_by != str(actor.user_id) and "ADMIN" not in actor.roles:
        raise CoreError(404, "NOT_FOUND", "not found")
    return {
        "job_id": str(job["id"]),
        "status": job["status"],
        "attempts": job["attempts"],
        "max_attempts": job["max_attempts"],
        "result": job["result"],
    }


def _load_candidates(session: TenantSession, bindings: list[dict[str, str]]) -> list[Candidate]:
    candidates: list[Candidate] = []
    for binding in bindings:
        catalog_status = session.execute(
            sa.text("SELECT status FROM tenant_catalog_versions WHERE id = :id"),
            {"id": binding["catalog_version_id"]},
        ).scalar()
        if catalog_status != ACTIVE:
            raise EnrichmentInputsMissing("catalogue is not available")
        items = session.execute(
            sa.text(
                "SELECT external_id, title FROM tenant_catalog_items "
                "WHERE catalog_version_id = :id ORDER BY external_id"
            ),
            {"id": binding["catalog_version_id"]},
        ).all()
        candidates.extend(
            {"field": binding["field"], "ref": item.external_id, "title": item.title}
            for item in items
        )
    return candidates


def run_enrichment_job(engine: Engine, job: ClaimedJob, provider: ChatProvider) -> dict[str, Any]:
    """Worker entry. Records UPDATE_ROWS proposals for human approval. Writes no spine rows."""
    spine_id = uuid.UUID(job.payload["spine_id"])
    version_id = uuid.UUID(job.payload["version_id"])
    requested_by = uuid.UUID(job.payload["requested_by"])
    bindings = _parse_bindings(job.payload.get("bindings"))

    with _session(engine, job.tenant_id, requested_by) as session, session.begin():
        version = (
            session.execute(
                sa.text(
                    "SELECT status::text AS status, content_revision FROM spine_versions "
                    "WHERE id = :v AND spine_id = :s"
                ),
                {"v": version_id, "s": spine_id},
            )
            .mappings()
            .one_or_none()
        )
        rows = session.execute(
            sa.text(
                "SELECT id, row_order, course_id_national, national_skill_statement, "
                "exam_objective_id, foundation_standard_ref FROM spine_rows "
                "WHERE spine_version_id = :v ORDER BY row_order"
            ),
            {"v": version_id},
        ).all()
        candidates = _load_candidates(session, bindings)

    if version is None or not rows:
        raise EnrichmentInputsMissing("enrichment inputs are missing")
    if version["status"] not in EDITABLE:
        raise EnrichmentNotEditable("version is not editable")
    if not candidates:
        raise NoCandidates("no candidates in the bound catalogues")
    if len(candidates) > MAX_CANDIDATES:
        raise CoreError(422, "INVALID_INPUT", "too many candidates")

    row_dicts = [
        {
            "course_id_national": r.course_id_national or "",
            "national_skill_statement": r.national_skill_statement or "",
            "exam_objective_id": r.exam_objective_id or "",
            "foundation_standard_ref": r.foundation_standard_ref or "",
        }
        for r in rows
    ]
    # The model call runs outside any database transaction.
    outcome = run_enrichment(provider, row_dicts, candidates)

    by_row: dict[int, dict[str, Any]] = {}
    for assignment in outcome["assignments"]:
        entry = by_row.setdefault(assignment["row"], {"set": {}, "evidence": {}})
        entry["set"][assignment["field"]] = assignment["ref"]
        entry["evidence"][assignment["field"]] = assignment["excerpt"]

    proposal_ids: list[str] = []
    for row_no, entry in sorted(by_row.items()):
        row = rows[row_no - 1]
        ref = governance.propose(
            engine,
            tenant_id=job.tenant_id,
            agent_name=AGENT_NAME,
            action=PROPOSAL_ACTION,
            resource_type="spine_version",
            resource_id=str(version_id),
            expected_revision=int(version["content_revision"]),
            change={
                "row_id": str(row.id),
                "row_order": int(row.row_order),
                "set": entry["set"],
                "evidence": entry["evidence"],
            },
        )
        proposal_ids.append(str(ref.id))

    detail = f"proposed={len(proposal_ids)} dropped={len(outcome['dropped'])}"
    with _session(engine, job.tenant_id, requested_by) as session, session.begin():
        session.execute(
            sa.text(
                "INSERT INTO audit_events (id, tenant_id, actor_id, action, entity_type, "
                "entity_id, spine_id, version_id, details) VALUES (:id, :tenant, :actor, "
                "'enrichment_proposed', 'spine_version', :entity, :spine, :version, "
                "CAST(:details AS jsonb))"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": job.tenant_id,
                "actor": requested_by,
                "entity": str(version_id),
                "spine": spine_id,
                "version": version_id,
                "details": '{"detail": "' + detail + '"}',
            },
        )
    return {"proposal_count": len(proposal_ids), "dropped_count": len(outcome["dropped"])}
