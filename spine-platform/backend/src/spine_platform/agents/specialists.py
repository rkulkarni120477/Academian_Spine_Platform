"""Review, evidence and USMO-normalisation specialists (Phase F).

Boundaries, enforced in code and tested:

- Tools take the tenant explicitly and run in a TenantSession. ``TOOL_NAMES`` lists them. None
  approves, commits, publishes, or mints an identifier.
- The review and evidence specialists are read-only. They write nothing.
- The USMO specialist may only propose a new title for a USMO entry that the application listed
  as a candidate. It proposes NORMALIZE_USMO; nothing applies it yet.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.agents import governance
from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.generation.pipeline import ChatProvider, extract_json_array
from spine_platform.spines.validation import mechanical_check

USMO_AGENT = "usmo_normalization"
USMO_ACTION = "NORMALIZE_USMO"
MAX_USMO_PROPOSALS = 50

TOOL_NAMES = (
    "read_review_findings",
    "read_evidence_links",
    "read_usmo_candidates",
    "propose_usmo_title",
)

USMO_SYSTEM_PROMPT = (
    "You normalise USMO entry titles for clarity. Use only the usmo_entry_id values you are "
    "given. Never invent an identifier. Return ONLY a JSON array of objects with keys "
    '"usmo_entry_id" and "new_title" (1 to 500 characters).'
)


def read_review_findings(
    engine: Engine, tenant_id: uuid.UUID, version_id: uuid.UUID
) -> dict[str, Any]:
    """Read-only mechanical check of a version's rows. Returns counts and warnings."""
    with TenantSession(engine, scope=TenantContext(tenant_id, None)) as s, s.begin():
        rows = [
            dict(r)
            for r in s.execute(
                sa.text("SELECT * FROM spine_rows WHERE spine_version_id = :v ORDER BY row_order"),
                {"v": version_id},
            ).mappings()
        ]
    report = mechanical_check(rows)
    return {
        "row_count": report.row_count,
        "passed": report.passed,
        "warnings": list(report.warnings),
    }


def read_evidence_links(engine: Engine, tenant_id: uuid.UUID, version_id: uuid.UUID) -> list[str]:
    """Read-only list of evidence IDs linked to a version."""
    with TenantSession(engine, scope=TenantContext(tenant_id, None)) as s, s.begin():
        return [
            str(r[0])
            for r in s.execute(
                sa.text(
                    "SELECT evidence_id FROM spine_version_evidence "
                    "WHERE spine_version_id = :v ORDER BY evidence_id"
                ),
                {"v": version_id},
            ).all()
        ]


def read_usmo_candidates(
    engine: Engine, tenant_id: uuid.UUID, version_id: uuid.UUID
) -> list[dict[str, str]]:
    """USMO entries referenced by approved concepts on this version's rows."""
    with TenantSession(engine, scope=TenantContext(tenant_id, None)) as s, s.begin():
        return [
            {"id": str(r.id), "usmo_id": r.usmo_id, "title": r.title}
            for r in s.execute(
                sa.text(
                    "SELECT DISTINCT e.id, e.usmo_id, e.title FROM usmo_entries e "
                    "JOIN concepts c ON c.usmo_entry_id = e.id AND c.tenant_id = e.tenant_id "
                    "JOIN spine_rows r ON r.id = c.spine_row_id AND r.tenant_id = c.tenant_id "
                    "WHERE r.spine_version_id = :v AND c.status = 'APPROVED' ORDER BY e.id"
                ),
                {"v": version_id},
            ).all()
        ]


def propose_usmo_title(
    engine: Engine,
    tenant_id: uuid.UUID,
    version_id: uuid.UUID,
    candidates: list[dict[str, str]],
    proposal: dict[str, Any],
) -> uuid.UUID | None:
    """Record one NORMALIZE_USMO proposal if the entry is a candidate and the title is valid."""
    by_id = {c["id"]: c for c in candidates}
    entry_id = str(proposal.get("usmo_entry_id", ""))
    new_title = str(proposal.get("new_title", "")).strip()
    current = by_id.get(entry_id)
    if current is None or not 1 <= len(new_title) <= 500 or new_title == current["title"]:
        return None
    with TenantSession(engine, scope=TenantContext(tenant_id, None)) as s, s.begin():
        revision = s.execute(
            sa.text("SELECT content_revision FROM spine_versions WHERE id = :v"), {"v": version_id}
        ).scalar_one()
    ref = governance.propose(
        engine,
        tenant_id=tenant_id,
        agent_name=USMO_AGENT,
        action=USMO_ACTION,
        resource_type="spine_version",
        resource_id=str(version_id),
        expected_revision=int(revision),
        change={"usmo_entry_id": entry_id, "field": "title", "new_title": new_title},
    )
    return ref.id


def propose_usmo_normalisations(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    version_id: uuid.UUID,
    provider: ChatProvider,
) -> dict[str, Any]:
    candidates = read_usmo_candidates(engine, tenant_id, version_id)
    if not candidates:
        return {"status": "NO_CANDIDATES", "proposal_ids": [], "dropped": 0}
    reply = provider.complete(
        system=USMO_SYSTEM_PROMPT, user=json.dumps(candidates, sort_keys=True)
    )
    try:
        entries = [e for e in extract_json_array(reply) if isinstance(e, dict)]
    except ValueError:
        entries = []
    proposed: list[str] = []
    dropped = 0
    for entry in entries[:MAX_USMO_PROPOSALS]:
        ref_id = propose_usmo_title(engine, tenant_id, version_id, candidates, entry)
        if ref_id is None:
            dropped += 1
        else:
            proposed.append(str(ref_id))
    return {"status": "PROPOSED", "proposal_ids": proposed, "dropped": dropped}
