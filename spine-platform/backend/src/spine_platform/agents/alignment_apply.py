"""Finalise one human-approved ALIGN_CATALOGUE proposal as an APPROVED alignment (Phase F).

The apply runs through the human approver engine, after ``governance.commit_approved`` has checked
the approval, the exact change, the revision and one-time execution. The database trigger
(migration 0025) then allows the insert only when it matches that approved proposal. The human who
applies is recorded as both creator and decider.
"""

from __future__ import annotations

import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.agents import governance
from spine_platform.agents.alignment import AGENT_NAME, PROPOSAL_ACTION
from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.spines import library as spine_library
from spine_platform.spines.core import CoreActor, CoreError

_APPLY_ROLES = {"CREATOR", "ADMIN"}


def apply_alignment(
    api_engine: Engine, human_engine: Engine, actor: CoreActor, proposal_id: uuid.UUID
) -> dict[str, Any]:
    if not actor.roles.intersection(_APPLY_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    with (
        TenantSession(human_engine, scope=TenantContext(actor.tenant_id, actor.user_id)) as s,
        s.begin(),
    ):
        proposal = (
            s.execute(
                sa.text(
                    "SELECT agent_name, action, resource_type, resource_id FROM action_proposals "
                    "WHERE id = :id"
                ),
                {"id": proposal_id},
            )
            .mappings()
            .one_or_none()
        )
        if proposal is None:
            raise CoreError(404, "NOT_FOUND", "not found")
        if (
            proposal["agent_name"] != AGENT_NAME
            or proposal["action"] != PROPOSAL_ACTION
            or proposal["resource_type"] != "spine_version"
        ):
            raise CoreError(409, "NOT_APPLICABLE", "this proposal is not an alignment change")
        version_id = uuid.UUID(proposal["resource_id"])
        spine_id, current = s.execute(
            sa.text("SELECT spine_id, content_revision FROM spine_versions WHERE id = :id"),
            {"id": version_id},
        ).one()
    spine_library.require_spine_writer(api_engine, actor, spine_id)

    created: list[uuid.UUID] = []

    def _apply(session: Any, change: dict[str, Any]) -> None:
        alignment_id = uuid.uuid4()
        session.execute(
            sa.text("SELECT set_config('app.apply_proposal_id', :p, true)"),
            {"p": str(proposal_id)},
        )
        session.execute(
            sa.text(
                "INSERT INTO alignments (id, tenant_id, concept_id, catalog_item_id, "
                "alignment_type, origin, status, rationale, created_by, decided_by, decided_at) "
                "VALUES (:id, :t, :concept, :item, :type, 'MANUAL', 'APPROVED', :rationale, "
                ":actor, :actor, now())"
            ),
            {
                "id": alignment_id,
                "t": actor.tenant_id,
                "concept": uuid.UUID(change["concept_id"]),
                "item": uuid.UUID(change["catalog_item_id"]),
                "type": change["alignment_type"],
                "rationale": str(change.get("rationale", ""))[:1000],
                "actor": actor.user_id,
            },
        )
        created.append(alignment_id)

    try:
        governance.commit_approved(
            human_engine,
            tenant_id=actor.tenant_id,
            proposal_id=proposal_id,
            current_revision=int(current),
            apply=_apply,
            actor_id=actor.user_id,
        )
    except governance.GovernanceError as exc:
        raise CoreError(exc.status_code, exc.code, exc.message) from exc
    return {"proposal_id": str(proposal_id), "status": "APPLIED", "alignment_id": str(created[0])}
