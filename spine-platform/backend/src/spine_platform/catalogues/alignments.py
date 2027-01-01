"""Concept alignments to catalogue items: writers propose, human reviewers decide.

Rules follow the reference app/services/usmo/concepts.py. A proposal starts PROPOSED. Only a
human SME_REVIEWER or ADMIN decides, through the human-approver role, and only from PROPOSED.
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Literal

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.spines.core import CoreActor, CoreError

WRITER_ROLES = frozenset({"CREATOR", "ADMIN"})
REVIEWER_ROLES = frozenset({"SME_REVIEWER", "ADMIN"})
_ALIGNMENT_TYPE = re.compile(r"^[A-Z][A-Z_]{0,39}$")
Decision = Literal["APPROVE", "REJECT"]


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def propose_alignment(
    engine: Engine,
    actor: CoreActor,
    concept_id: uuid.UUID,
    catalog_item_id: uuid.UUID,
    alignment_type: str,
    rationale: str,
) -> dict[str, Any]:
    if not actor.roles.intersection(WRITER_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    if not _ALIGNMENT_TYPE.fullmatch(alignment_type):
        raise CoreError(
            422, "INVALID_INPUT", "alignment_type must be upper-case letters or underscore"
        )
    alignment_id = uuid.uuid4()
    with _session(engine, actor) as session, session.begin():
        if (
            session.execute(
                sa.text("SELECT 1 FROM concepts WHERE id = :id AND tenant_id = :tenant"),
                {"id": concept_id, "tenant": actor.tenant_id},
            ).scalar()
            is None
        ):
            raise CoreError(404, "NOT_FOUND", "concept not found")
        if (
            session.execute(
                sa.text(
                    "SELECT 1 FROM tenant_catalog_items WHERE id = :id AND tenant_id = :tenant"
                ),
                {"id": catalog_item_id, "tenant": actor.tenant_id},
            ).scalar()
            is None
        ):
            raise CoreError(404, "NOT_FOUND", "catalog item not found")
        session.execute(
            sa.text(
                "INSERT INTO alignments (id, tenant_id, concept_id, catalog_item_id, "
                "alignment_type, origin, status, rationale, created_by) VALUES (:id, :tenant, "
                ":concept, :item, :type, 'MANUAL', 'PROPOSED', :rationale, :user)"
            ),
            {
                "id": alignment_id,
                "tenant": actor.tenant_id,
                "concept": concept_id,
                "item": catalog_item_id,
                "type": alignment_type,
                "rationale": rationale.strip()[:2000],
                "user": actor.user_id,
            },
        )
    return {
        "id": str(alignment_id),
        "concept_id": str(concept_id),
        "catalog_item_id": str(catalog_item_id),
        "alignment_type": alignment_type,
        "status": "PROPOSED",
    }


def decide_alignment(
    human_engine: Engine, actor: CoreActor, alignment_id: uuid.UUID, decision: Decision
) -> dict[str, Any]:
    """Human decision on the human-approver engine. The trigger repeats the checks."""
    if not actor.roles.intersection(REVIEWER_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    new_status = "APPROVED" if decision == "APPROVE" else "REJECTED"
    with _session(human_engine, actor) as session, session.begin():
        current = session.execute(
            sa.text("SELECT status FROM alignments WHERE id = :id AND tenant_id = :tenant"),
            {"id": alignment_id, "tenant": actor.tenant_id},
        ).scalar()
        if current is None:
            raise CoreError(404, "NOT_FOUND", "alignment not found")
        if current != "PROPOSED":
            raise CoreError(
                422,
                "INVALID_INPUT",
                f"only a PROPOSED alignment can be decided (this one is {current})",
            )
        session.execute(
            sa.text(
                "UPDATE alignments SET status = :status, decided_by = :user "
                "WHERE id = :id AND tenant_id = :tenant"
            ),
            {
                "status": new_status,
                "user": actor.user_id,
                "id": alignment_id,
                "tenant": actor.tenant_id,
            },
        )
    return {"id": str(alignment_id), "status": new_status}


__all__ = ["decide_alignment", "propose_alignment"]
