"""One entry point for applying an approved agent proposal, chosen by its action (Phase F)."""

from __future__ import annotations

import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.agents import alignment_apply
from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.enrichment import apply as enrichment_apply
from spine_platform.mcp import writes as mcp_writes
from spine_platform.spines.core import CoreActor, CoreError


def apply_approved(
    api_engine: Engine, human_engine: Engine, actor: CoreActor, proposal_id: uuid.UUID
) -> dict[str, Any]:
    with (
        TenantSession(human_engine, scope=TenantContext(actor.tenant_id, actor.user_id)) as s,
        s.begin(),
    ):
        action = s.execute(
            sa.text("SELECT action FROM action_proposals WHERE id = :id"), {"id": proposal_id}
        ).scalar_one_or_none()
    if action is None:
        raise CoreError(404, "NOT_FOUND", "not found")
    if action == enrichment_apply.PROPOSAL_ACTION:
        return enrichment_apply.apply_enrichment(api_engine, human_engine, actor, proposal_id)
    if action == mcp_writes.ACTION:
        return mcp_writes.apply_update(api_engine, human_engine, actor, proposal_id)
    if action == alignment_apply.PROPOSAL_ACTION:
        return alignment_apply.apply_alignment(api_engine, human_engine, actor, proposal_id)
    raise CoreError(409, "NOT_APPLICABLE", "this action has no apply step")
