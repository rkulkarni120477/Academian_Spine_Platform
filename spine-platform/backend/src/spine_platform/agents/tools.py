"""Typed, tenant-bound tools for agents (Phase F slice 1).

Agents receive only the tools in AGENT_TOOLS. Each tool is bound to one tenant at construction.
There is no approve, commit, publish or identifier-minting tool, and agents never get an engine.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy.engine import Engine

from spine_platform.agents import governance


@dataclass(frozen=True)
class ProposeTool:
    """Bound to one tenant and one agent identity."""

    engine: Engine
    tenant_id: uuid.UUID
    agent_name: str

    def __call__(
        self,
        *,
        action: str,
        resource_type: str,
        resource_id: str,
        expected_revision: int,
        change: dict[str, Any],
    ) -> governance.ProposalRef:
        return governance.propose(
            self.engine,
            tenant_id=self.tenant_id,
            agent_name=self.agent_name,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            expected_revision=expected_revision,
            change=change,
        )


AGENT_TOOLS: tuple[str, ...] = ("propose_change",)
