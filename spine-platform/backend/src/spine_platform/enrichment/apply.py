"""Apply one human-approved enrichment proposal to a spine row (Phase E).

Writes happen only through the human approver engine, after ``governance.commit_approved``
has checked the approval, the exact change, the content revision and one-time execution.
The database guard (migration 0021) then allows the two reference columns for that row only.
"""

from __future__ import annotations

import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.agents import governance
from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.enrichment.graph import ENRICHABLE_FIELDS
from spine_platform.spines import library as spine_library
from spine_platform.spines.core import CoreActor, CoreError

AGENT_NAME = "enrichment"
PROPOSAL_ACTION = "UPDATE_ROWS"
_APPLY_ROLES = {"CREATOR", "ADMIN"}


def _apply_change(
    session: Any, change: dict[str, Any], *, proposal_id: uuid.UUID, version_id: uuid.UUID
) -> None:
    """Write the approved reference values for one row, inside commit_approved's transaction."""
    values = change.get("set")
    if not isinstance(values, dict) or not values or not set(values) <= ENRICHABLE_FIELDS:
        raise governance.GovernanceError(
            "CHANGE_REFUSED", "change names a field that is not enrichable", 409
        )
    session.execute(
        sa.text("SELECT set_config('app.apply_proposal_id', :id, true)"),
        {"id": str(proposal_id)},
    )
    assignments = ", ".join(f"{name} = :{name}" for name in sorted(values))
    result = session.execute(
        sa.text(
            f"UPDATE spine_rows SET {assignments} "  # field names are checked above
            "WHERE tenant_id = current_tenant_id() AND id = :row_id AND spine_version_id = :version"
        ),
        {**values, "row_id": uuid.UUID(change["row_id"]), "version": version_id},
    )
    if result.rowcount != 1:
        raise governance.GovernanceError("ROW_NOT_FOUND", "row not found in this version", 409)


def apply_enrichment(
    api_engine: Engine, human_engine: Engine, actor: CoreActor, proposal_id: uuid.UUID
) -> dict[str, Any]:
    """Apply one approved UPDATE_ROWS proposal written by the enrichment agent."""
    if not actor.roles.intersection(_APPLY_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    with (
        TenantSession(human_engine, scope=TenantContext(actor.tenant_id, actor.user_id)) as s,
        s.begin(),
    ):
        proposal = (
            s.execute(
                sa.text(
                    "SELECT agent_name, action, resource_type, resource_id, change "
                    "FROM action_proposals WHERE id = :id"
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
            raise CoreError(409, "NOT_APPLICABLE", "this proposal is not an enrichment change")
        version_id = uuid.UUID(proposal["resource_id"])
        spine_id, current = s.execute(
            sa.text("SELECT spine_id, content_revision FROM spine_versions WHERE id = :id"),
            {"id": version_id},
        ).one()
    spine_library.require_spine_writer(api_engine, actor, spine_id)

    try:
        result = governance.commit_approved(
            human_engine,
            tenant_id=actor.tenant_id,
            proposal_id=proposal_id,
            current_revision=int(current),
            apply=lambda session, c: _apply_change(
                session, c, proposal_id=proposal_id, version_id=version_id
            ),
        )
    except governance.GovernanceError as exc:
        raise CoreError(exc.status_code, exc.code, exc.message) from exc
    return {"proposal_id": str(proposal_id), "status": "APPLIED", "row_id": result.get("row_id")}
