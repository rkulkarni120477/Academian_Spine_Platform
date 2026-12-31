"""LangGraph supervisor and specialist agents (Phase F slice 2).

The supervisor routes one task to one specialist. Each specialist proposes a change through its
own tenant-bound ProposeTool and stops there. No node in this graph can approve, commit, publish
or mint an identifier: those are human actions in the API, not agent nodes.

Not yet built: model calls (the specialists are deterministic and take the change from the
task), and the durable PostgreSQL checkpointer. The graph is compiled without a checkpointer.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from spine_platform.agents.tools import ProposeTool

SPECIALISTS: tuple[str, ...] = (
    "generation",
    "source_evidence",
    "usmo_normalization",
    "catalogue_alignment",
    "review_assistant",
)

# Action each specialist may propose. A specialist cannot propose outside its own action.
SPECIALIST_ACTIONS: Mapping[str, str] = {
    "generation": "GENERATE_VERSION",
    "source_evidence": "DELETE_SOURCE",
    "usmo_normalization": "NORMALIZE_USMO",
    "catalogue_alignment": "ALIGN_CATALOGUE",
    "review_assistant": "UPDATE_ROWS",
}


class SupervisorState(TypedDict, total=False):
    task: str
    specialist: str
    resource_type: str
    resource_id: str
    expected_revision: int
    change: dict[str, Any]
    proposal_id: str
    proposal_hash: str
    error: str


def _route(state: SupervisorState) -> str:
    specialist = state.get("specialist", "")
    return specialist if specialist in SPECIALIST_ACTIONS else END


def build_supervisor(tools: Mapping[str, ProposeTool]):
    """Build the graph for a set of tenant-bound tools, one per specialist name."""
    missing = set(SPECIALIST_ACTIONS) - set(tools)
    if missing:
        raise ValueError(f"missing propose tools for: {sorted(missing)}")

    def supervisor(state: SupervisorState) -> dict[str, Any]:
        specialist = state.get("task", "")
        if specialist not in SPECIALIST_ACTIONS:
            return {"specialist": "", "error": "unknown task"}
        return {"specialist": specialist}

    def specialist_node(name: str):
        def run(state: SupervisorState) -> dict[str, Any]:
            change = state.get("change")
            if not isinstance(change, dict):
                return {"error": "a change is required"}
            ref = tools[name](
                action=SPECIALIST_ACTIONS[name],
                resource_type=state.get("resource_type", "spine_version"),
                resource_id=state.get("resource_id", ""),
                expected_revision=int(state.get("expected_revision", 0)),
                change=change,
            )
            return {"proposal_id": str(ref.id), "proposal_hash": ref.proposal_hash}

        return run

    graph = StateGraph(SupervisorState)
    graph.add_node("supervisor", supervisor)
    for name in SPECIALIST_ACTIONS:
        graph.add_node(name, specialist_node(name))
        graph.add_edge(name, END)
    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges("supervisor", _route, [*SPECIALIST_ACTIONS, END])
    return graph.compile()
