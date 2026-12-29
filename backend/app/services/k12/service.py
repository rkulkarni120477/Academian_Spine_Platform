"""Run the K-12 graph and persist its rows as a NEW DRAFT Spine version.

Guarantees:

- Authorization is checked before any model call (``require_writer``). Deny by default.
- Creates a NEW version with status DRAFT. Existing versions are read only for lineage and are
  never modified, so APPROVED and PUBLISHED content is untouched.
- Writes the 14-column national projection through the contract validator, plus the K-12 extras
  (standard refs, USMO ID, certificates, objectives) in ``spine_rows.k12_fields``. No code path
  here sets IN_REVIEW, APPROVED or PUBLISHED. Approval and publish stay human actions.
- Failures raise ``K12ServiceError`` with a fixed code. Provider and stack text are not returned.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.k12_graph import run_k12
from app.db.models import AuditEvent, Spine, SpineRow, SpineVersion, VersionStatus
from app.db.session import set_tenant_context
from app.services.identity import Principal
from app.services.k12.build import K12Build
from app.services.k12.params import K12Inputs
from app.services.llm.provider import ChatProvider
from app.services.spine import authoring
from app.services.spine.contract import FIELD_TO_HEADER, ContractViolation, validate_field_write

# Columns of the 14-column national schema that a K-12 row fills. Everything else stays blank.
_NATIONAL_FROM_ROW: tuple[str, ...] = (
    "course_id_national",
    "national_cluster",
    "national_pathway",
    "competency_domain",
    "national_skill_statement",
)


class K12ServiceError(Exception):
    """A fixed, user-safe code. The message is never provider or stack text."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class K12DraftResult:
    version: SpineVersion
    row_count: int
    warnings: list[str] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)


def national_fields(row: Mapping[str, Any]) -> dict[str, str]:
    """The 14-column projection of one built K-12 row, validated by the national contract."""
    values = {name: "" for name in FIELD_TO_HEADER}
    for name in _NATIONAL_FROM_ROW:
        values[name] = str(row.get(name) or "")
    try:
        return {name: validate_field_write(name, value) for name, value in values.items()}
    except ContractViolation as exc:
        raise K12ServiceError("contract_violation") from exc


def k12_extras(row: Mapping[str, Any]) -> dict[str, Any]:
    """The K-12 fields outside the 14-column projection, as JSON-safe strings and mappings."""
    return {
        "fields": {str(k): str(v or "") for k, v in dict(row.get("k12_fields") or {}).items()},
        "usmo_id": str(row.get("usmo_id") or ""),
        "usmo_objectives": [str(o) for o in row.get("usmo_objectives") or []],
        "certificates": {
            str(set_key): {str(p): str(v or "") for p, v in dict(parts).items()}
            for set_key, parts in dict(row.get("certificates") or {}).items()
        },
    }


def _insert_draft(db: Session, principal: Principal, spine: Spine, built: K12Build) -> SpineVersion:
    tenant_id = principal.tenant.id
    # Serialize version numbering per Spine, as clone_version and the generation runner do.
    db.execute(select(Spine.id).where(Spine.id == spine.id).with_for_update())
    next_number = db.scalar(
        select(func.coalesce(func.max(SpineVersion.version_number), 0)).where(
            SpineVersion.spine_id == spine.id
        )
    )
    parent_id = db.scalar(
        select(SpineVersion.id)
        .where(SpineVersion.spine_id == spine.id)
        .order_by(SpineVersion.version_number.desc())
        .limit(1)
    )
    version = SpineVersion(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        spine_id=spine.id,
        version_number=int(next_number or 0) + 1,
        status=VersionStatus.DRAFT,
        parent_version_id=parent_id,
        created_by=principal.user.id,
    )
    db.add(version)
    db.flush()
    for position, row in enumerate(built.rows, start=1):
        db.add(
            SpineRow(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                version_id=version.id,
                position=position,
                content_revision=1,
                k12_fields=k12_extras(row),
                **national_fields(row),
            )
        )
    db.add(
        AuditEvent(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            actor_user_id=principal.user.id,
            action="k12_generation_succeeded",
            entity_type="spine_version",
            entity_id=version.id,
            detail=f"rows={len(built.rows)}",
        )
    )
    return version


def generate_k12_draft(
    db: Session,
    principal: Principal,
    spine: Spine,
    provider: ChatProvider,
    *,
    inputs: K12Inputs,
    source_extracts: Mapping[str, Mapping[str, Any]] | None = None,
    certificate_extracts: Mapping[str, Mapping[str, Any]] | None = None,
    usmo_ids: Mapping[str, str] | None = None,
    evidence: Sequence[str] = (),
) -> K12DraftResult:
    """Authorize, run the graph, and write one new DRAFT version. Returns the version and reports.

    ``usmo_ids`` are the registry candidates for USMO text (caller-supplied). ``source_extracts``
    and ``certificate_extracts`` come from the crawl stage. Nothing is minted here.
    """
    authoring.require_writer(principal, spine)
    set_tenant_context(db, principal.tenant.id)
    state = run_k12(
        provider,
        inputs,
        source_extracts=source_extracts,
        certificate_extracts=certificate_extracts,
        usmo_ids=usmo_ids,
        evidence=evidence,
    )
    built: K12Build = state["build"]
    if not built.rows:
        raise K12ServiceError("no_valid_rows")
    # Validate every projection before the first insert so a bad row writes nothing.
    for row in built.rows:
        national_fields(row)
    version = _insert_draft(db, principal, spine, built)
    db.commit()
    return K12DraftResult(
        version=version,
        row_count=len(built.rows),
        warnings=[*state.get("warnings", []), *built.warnings],
        errors=list(state.get("errors", [])),
        summary=dict(state.get("summary", {})),
    )
