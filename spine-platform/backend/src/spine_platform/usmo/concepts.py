"""Concept proposals and human decisions (reference model).

A concept ties one spine row to one USMO entry and starts PROPOSED. Writers (CREATOR, ADMIN)
propose through the API role. Only a human reviewer (SME_REVIEWER, ADMIN) decides, through the
human-approver role, and only from PROPOSED. Database triggers enforce both rules.
"""

from __future__ import annotations

import uuid
from typing import Any, Literal

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.spines.core import CoreActor, CoreError

WRITER_ROLES = frozenset({"CREATOR", "ADMIN"})
REVIEWER_ROLES = frozenset({"SME_REVIEWER", "ADMIN"})
LABEL_MAX = 500
Decision = Literal["APPROVE", "REJECT"]


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def propose_concept(
    engine: Engine,
    actor: CoreActor,
    spine_row_id: uuid.UUID,
    usmo_entry_id: uuid.UUID,
    label: str,
) -> dict[str, Any]:
    if not actor.roles.intersection(WRITER_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    text = label.strip()
    if not text or len(text) > LABEL_MAX:
        raise CoreError(
            422, "INVALID_INPUT", f"label is required and must be at most {LABEL_MAX} characters"
        )
    concept_id = uuid.uuid4()
    with _session(engine, actor) as session, session.begin():
        row_found = session.execute(
            sa.text("SELECT 1 FROM spine_rows WHERE id = :id AND tenant_id = :tenant"),
            {"id": spine_row_id, "tenant": actor.tenant_id},
        ).scalar()
        if row_found is None:
            raise CoreError(404, "NOT_FOUND", "spine row not found")
        entry_found = session.execute(
            sa.text("SELECT 1 FROM usmo_entries WHERE id = :id AND tenant_id = :tenant"),
            {"id": usmo_entry_id, "tenant": actor.tenant_id},
        ).scalar()
        if entry_found is None:
            raise CoreError(404, "NOT_FOUND", "USMO entry not found")
        session.execute(
            sa.text(
                "INSERT INTO concepts (id, tenant_id, spine_row_id, usmo_entry_id, label, origin, "
                "status, created_by) VALUES (:id, :tenant, :row, :entry, :label, 'MANUAL', "
                "'PROPOSED', :user)"
            ),
            {
                "id": concept_id,
                "tenant": actor.tenant_id,
                "row": spine_row_id,
                "entry": usmo_entry_id,
                "label": text,
                "user": actor.user_id,
            },
        )
    return {
        "id": str(concept_id),
        "spine_row_id": str(spine_row_id),
        "usmo_entry_id": str(usmo_entry_id),
        "label": text,
        "status": "PROPOSED",
    }


def decide_concept(
    human_engine: Engine, actor: CoreActor, concept_id: uuid.UUID, decision: Decision
) -> dict[str, Any]:
    """Human decision. Runs on the human-approver engine; the trigger repeats the checks."""
    if not actor.roles.intersection(REVIEWER_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    new_status = "APPROVED" if decision == "APPROVE" else "REJECTED"
    with _session(human_engine, actor) as session, session.begin():
        current = session.execute(
            sa.text("SELECT status FROM concepts WHERE id = :id AND tenant_id = :tenant"),
            {"id": concept_id, "tenant": actor.tenant_id},
        ).scalar()
        if current is None:
            raise CoreError(404, "NOT_FOUND", "concept not found")
        if current != "PROPOSED":
            raise CoreError(
                422,
                "INVALID_INPUT",
                f"only a PROPOSED concept can be decided (this one is {current})",
            )
        session.execute(
            sa.text(
                "UPDATE concepts SET status = :status, decided_by = :user "
                "WHERE id = :id AND tenant_id = :tenant"
            ),
            {
                "status": new_status,
                "user": actor.user_id,
                "id": concept_id,
                "tenant": actor.tenant_id,
            },
        )
    return {"id": str(concept_id), "status": new_status}


__all__ = ["decide_concept", "propose_concept"]
