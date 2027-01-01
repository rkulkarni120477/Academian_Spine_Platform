"""LangGraph supervisor for the Phase F specialists.

One supervised run handles one task: ``alignment``, ``usmo``, ``review`` or ``evidence``. The
supervisor reads the task, routes to one specialist node, and records the result in a checkpoint
that belongs to the tenant. Unknown tasks end with no work done.
"""

from __future__ import annotations

import json
import uuid
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.engine import Engine

from spine_platform.agents import alignment, specialists
from spine_platform.agents.checkpoints import TenantCheckpointSaver
from spine_platform.generation.pipeline import ChatProvider

TASKS = ("alignment", "usmo", "review", "evidence")


class SupervisorState(TypedDict, total=False):
    task: str
    version_id: str
    result: dict[str, Any]


def _alignment_node(
    engine: Engine, provider: ChatProvider, tenant_id: uuid.UUID, version_id: uuid.UUID
):
    candidates = alignment.read_alignment_candidates(engine, tenant_id, None, version_id)
    if not candidates["concepts"] or not candidates["catalog_items"]:
        return {"status": "NO_CANDIDATES", "proposal_ids": [], "dropped": 0}
    reply = provider.complete(
        system=alignment.SYSTEM_PROMPT, user=json.dumps(candidates, sort_keys=True)
    )
    proposed: list[str] = []
    dropped = 0
    for entry in alignment._parse(reply)[: alignment.MAX_PROPOSALS]:
        ref_id = alignment.propose_alignment(engine, tenant_id, version_id, candidates, entry)
        if ref_id is None:
            dropped += 1
        else:
            proposed.append(str(ref_id))
    return {"status": "PROPOSED", "proposal_ids": proposed, "dropped": dropped}


def build_supervisor(
    *,
    engine: Engine,
    provider: ChatProvider,
    saver: TenantCheckpointSaver,
    tenant_id: uuid.UUID,
):
    def route(state: SupervisorState) -> str:
        return state["task"] if state.get("task") in TASKS else END

    def run_alignment(state: SupervisorState) -> dict[str, Any]:
        version = uuid.UUID(state["version_id"])
        return {"result": _alignment_node(engine, provider, tenant_id, version)}

    def run_usmo(state: SupervisorState) -> dict[str, Any]:
        version = uuid.UUID(state["version_id"])
        return {
            "result": specialists.propose_usmo_normalisations(
                engine, tenant_id=tenant_id, version_id=version, provider=provider
            )
        }

    def run_review(state: SupervisorState) -> dict[str, Any]:
        version = uuid.UUID(state["version_id"])
        return {"result": specialists.read_review_findings(engine, tenant_id, version)}

    def run_evidence(state: SupervisorState) -> dict[str, Any]:
        version = uuid.UUID(state["version_id"])
        return {
            "result": {"evidence_ids": specialists.read_evidence_links(engine, tenant_id, version)}
        }

    graph = StateGraph(SupervisorState)
    graph.add_node("alignment", run_alignment)
    graph.add_node("usmo", run_usmo)
    graph.add_node("review", run_review)
    graph.add_node("evidence", run_evidence)
    # The task is read from the input state, so routing is a plain conditional from START.
    graph.add_conditional_edges(START, route, {t: t for t in TASKS} | {END: END})
    for task in TASKS:
        graph.add_edge(task, END)
    return graph.compile(checkpointer=saver)


def run_task(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    version_id: uuid.UUID,
    task: str,
    provider: ChatProvider,
    thread_id: str | None = None,
) -> dict[str, Any]:
    """Run one supervised task. The thread is tenant-scoped by the checkpoint saver."""
    if task not in TASKS:
        raise ValueError("unknown task")
    saver = TenantCheckpointSaver(engine, tenant_id=tenant_id, actor_id=None)
    graph = build_supervisor(engine=engine, provider=provider, saver=saver, tenant_id=tenant_id)
    thread = thread_id or f"{tenant_id}:{task}:{version_id}:{uuid.uuid4()}"
    state = graph.invoke(
        {"task": task, "version_id": str(version_id)},
        {"configurable": {"thread_id": thread}},
    )
    return {"thread_id": thread, "task": task, "result": state.get("result", {})}


__all__ = ["TASKS", "build_supervisor", "run_task"]
