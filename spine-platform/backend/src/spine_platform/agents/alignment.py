"""Catalogue-alignment specialist under a LangGraph supervisor (Phase F, first slice).

Boundaries, all enforced in code:

- Tools are typed and tenant-bound. They take the tenant explicitly and run in a TenantSession.
  No tool approves, commits, publishes, or mints an identifier. ``TOOL_NAMES`` is checked by a
  test.
- The specialist may only propose alignments whose concept and catalogue-item IDs appear in the
  candidate lists the application read from the database. Anything else is dropped.
- A proposal is an ``ActionProposal`` (ALIGN_CATALOGUE). Nothing is written to ``alignments``.
  A human approval and ``governance.commit_approved`` are required for any commit.
- The graph checkpoints through TenantCheckpointSaver, so a thread resumes only inside its tenant.
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any, TypedDict

import sqlalchemy as sa
from langgraph.graph import END, START, StateGraph
from sqlalchemy.engine import Engine

from spine_platform.agents import governance
from spine_platform.agents.checkpoints import TenantCheckpointSaver
from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.generation.pipeline import ChatProvider, extract_json_array

AGENT_NAME = "alignment"
PROPOSAL_ACTION = "ALIGN_CATALOGUE"
ALIGNMENT_TYPE = re.compile(r"^[A-Z][A-Z_]{0,39}$")
MAX_PROPOSALS = 50

# The only tools an agent may call. Checked by tests: none approves, commits or mints IDs.
TOOL_NAMES = ("read_alignment_candidates", "propose_alignment")

SYSTEM_PROMPT = (
    "You align approved CTE concepts to catalogue items. Use only the concept_id and "
    "catalog_item_id values in the lists you are given. Never invent an identifier. Return ONLY "
    'a JSON array of objects with keys "concept_id", "catalog_item_id", "alignment_type" '
    '(uppercase words with underscores) and "rationale".'
)


class AlignmentState(TypedDict, total=False):
    tenant_id: str
    version_id: str
    concepts: list[dict[str, str]]
    catalog_items: list[dict[str, str]]
    proposal_ids: list[str]
    dropped: int
    status: str


def read_alignment_candidates(
    engine: Engine, tenant_id: uuid.UUID, user_id: uuid.UUID | None, version_id: uuid.UUID
) -> dict[str, list[dict[str, str]]]:
    """Approved concepts on this version's rows, and items in active catalogue versions."""
    with TenantSession(engine, scope=TenantContext(tenant_id, user_id)) as s, s.begin():
        concepts = [
            {"id": str(r.id), "label": r.label}
            for r in s.execute(
                sa.text(
                    "SELECT c.id, c.label FROM concepts c JOIN spine_rows r "
                    "ON r.id = c.spine_row_id AND r.tenant_id = c.tenant_id "
                    "WHERE r.spine_version_id = :v AND c.status = 'APPROVED' ORDER BY c.id"
                ),
                {"v": version_id},
            ).all()
        ]
        items = [
            {
                "id": str(r.id),
                "external_id": r.external_id,
                "title": r.title,
                "catalog_key": r.catalog_key,
            }
            for r in s.execute(
                sa.text(
                    "SELECT i.id, i.external_id, i.title, v.catalog_key "
                    "FROM tenant_catalog_items i "
                    "JOIN tenant_catalog_versions v ON v.id = i.catalog_version_id "
                    "AND v.tenant_id = i.tenant_id WHERE v.status = 'ACTIVE' ORDER BY i.id"
                )
            ).all()
        ]
    return {"concepts": concepts, "catalog_items": items}


def propose_alignment(
    engine: Engine,
    tenant_id: uuid.UUID,
    version_id: uuid.UUID,
    candidates: dict[str, list[dict[str, str]]],
    proposal: dict[str, Any],
) -> uuid.UUID | None:
    """Record one alignment proposal if its IDs are candidates. Returns the proposal id or None."""
    concept_ids = {c["id"] for c in candidates["concepts"]}
    item_ids = {c["id"] for c in candidates["catalog_items"]}
    concept_id = str(proposal.get("concept_id", ""))
    item_id = str(proposal.get("catalog_item_id", ""))
    alignment_type = str(proposal.get("alignment_type", ""))
    rationale = str(proposal.get("rationale", ""))[:1000]
    if concept_id not in concept_ids or item_id not in item_ids:
        return None
    if not ALIGNMENT_TYPE.match(alignment_type):
        return None
    with TenantSession(engine, scope=TenantContext(tenant_id, None)) as s, s.begin():
        revision = s.execute(
            sa.text("SELECT content_revision FROM spine_versions WHERE id = :v"), {"v": version_id}
        ).scalar_one()
    ref = governance.propose(
        engine,
        tenant_id=tenant_id,
        agent_name=AGENT_NAME,
        action=PROPOSAL_ACTION,
        resource_type="spine_version",
        resource_id=str(version_id),
        expected_revision=int(revision),
        change={
            "concept_id": concept_id,
            "catalog_item_id": item_id,
            "alignment_type": alignment_type,
            "rationale": rationale,
        },
    )
    return ref.id


def _parse(reply: str) -> list[dict[str, Any]]:
    try:
        parsed = extract_json_array(reply)
    except (ValueError, json.JSONDecodeError):
        return []
    return [entry for entry in parsed if isinstance(entry, dict)]


def build_graph(
    *,
    engine: Engine,
    provider: ChatProvider,
    saver: TenantCheckpointSaver,
    tenant_id: uuid.UUID,
):
    """Supervisor routes to the alignment specialist, which reads candidates and proposes."""

    def supervisor(state: AlignmentState) -> dict[str, Any]:
        version_id = uuid.UUID(state["version_id"])
        candidates = read_alignment_candidates(engine, tenant_id, None, version_id)
        return {
            "concepts": candidates["concepts"],
            "catalog_items": candidates["catalog_items"],
            "status": "ROUTED"
            if candidates["concepts"] and candidates["catalog_items"]
            else "NO_CANDIDATES",
        }

    def route(state: AlignmentState) -> str:
        return "alignment" if state.get("status") == "ROUTED" else END

    def alignment(state: AlignmentState) -> dict[str, Any]:
        version_id = uuid.UUID(state["version_id"])
        candidates = {"concepts": state["concepts"], "catalog_items": state["catalog_items"]}
        user = json.dumps(candidates, sort_keys=True)
        reply = provider.complete(system=SYSTEM_PROMPT, user=user)
        proposed: list[str] = []
        dropped = 0
        for entry in _parse(reply)[:MAX_PROPOSALS]:
            ref_id = propose_alignment(engine, tenant_id, version_id, candidates, entry)
            if ref_id is None:
                dropped += 1
            else:
                proposed.append(str(ref_id))
        return {"proposal_ids": proposed, "dropped": dropped, "status": "PROPOSED"}

    graph = StateGraph(AlignmentState)
    graph.add_node("supervisor", supervisor)
    graph.add_node("alignment", alignment)
    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges("supervisor", route, {"alignment": "alignment", END: END})
    graph.add_edge("alignment", END)
    return graph.compile(checkpointer=saver)


def run_alignment(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    version_id: uuid.UUID,
    provider: ChatProvider,
    thread_id: str | None = None,
) -> dict[str, Any]:
    """Run one supervised alignment pass. The thread is tenant-scoped by the saver."""
    saver = TenantCheckpointSaver(engine, tenant_id=tenant_id, actor_id=None)
    graph = build_graph(engine=engine, provider=provider, saver=saver, tenant_id=tenant_id)
    thread = thread_id or f"{tenant_id}:alignment:{version_id}:{uuid.uuid4()}"
    config = {"configurable": {"thread_id": thread}}
    state = graph.invoke({"tenant_id": str(tenant_id), "version_id": str(version_id)}, config)
    return {
        "thread_id": thread,
        "status": state.get("status"),
        "proposal_ids": state.get("proposal_ids", []),
        "dropped": state.get("dropped", 0),
    }


__all__ = [
    "AGENT_NAME",
    "PROPOSAL_ACTION",
    "TOOL_NAMES",
    "build_graph",
    "propose_alignment",
    "read_alignment_candidates",
    "run_alignment",
]
