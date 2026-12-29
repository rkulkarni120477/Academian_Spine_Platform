"""K-12 graph: form inputs and source extracts -> params -> rows -> fill -> repair -> build.

Hard rules enforced here:

- Model calls go only through the injected ``ChatProvider`` (Bedrock in production). No node
  reads a model name or talks to a network service.
- The graph returns candidate rows and reports. It has no node that writes a Spine version,
  approves, or publishes. Persistence is in ``app.services.k12.service``.
- Identifiers: refs cited by the model are resolved only through the reference index built from
  the extracts. USMO IDs come only from ``usmo_ids`` candidates supplied by the caller. Nothing
  here mints an ID or a URI.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.services.k12.build import K12Build, build_k12_rows, completion_summary, generation_errors
from app.services.k12.fill import fill_missed_sources, repair_usmo_wording
from app.services.k12.params import K12Inputs, k12_params_block
from app.services.k12.prompts import load_prompt
from app.services.k12.reference import build_ref_index
from app.services.k12.rows import K12ParseError, extract_k12_rows, salvage_json_objects
from app.services.llm.provider import ChatProvider

# The spine guide plus the output contract that the parser in ``rows.py`` reads.
_OUTPUT_CONTRACT = (
    '\nReturn ONLY one JSON object of the form {"rows": [ ... ]}. Each row has exactly these keys: '
    '"k12_subject" (string), "usmo" (one sentence), "objectives" (array of strings, empty when '
    'the USMO has one objective), and "refs" (array of ref codes copied from the input, such as '
    '"TX12"). Never write ids, standard text, URIs or USMO IDs. '
    "Do not write anything outside the JSON."
)


class K12State(TypedDict, total=False):
    inputs: K12Inputs
    source_extracts: dict[str, Mapping[str, Any]]
    certificate_extracts: dict[str, Mapping[str, Any]]
    usmo_ids: dict[str, str]
    evidence: list[str]
    ref_index: dict[str, dict[str, Any]]
    params: str
    rows: list[dict[str, Any]]
    warnings: list[str]
    build: K12Build
    errors: list[dict[str, Any]]
    summary: dict[str, Any]


def _system_prompt() -> str:
    return load_prompt("k12_usmo_spine_v2") + _OUTPUT_CONTRACT


def _params(state: K12State) -> K12State:
    extracts = state.get("source_extracts") or {}
    certificates = state.get("certificate_extracts") or {}
    inputs = state["inputs"]
    return {
        "ref_index": build_ref_index(extracts, certificates),
        "params": k12_params_block(
            inputs,
            state.get("evidence") or (),
            extracts,
            certificates,
        ),
    }


def _extract(provider: ChatProvider) -> Any:
    def node(state: K12State) -> K12State:
        warnings = list(state.get("warnings") or [])
        reply = provider.complete(system=_system_prompt(), user=state.get("params", ""))
        try:
            rows = extract_k12_rows(reply, state.get("ref_index"), warnings)
        except K12ParseError:
            # A reply cut off mid-JSON keeps its complete rows; the partial last row is dropped.
            salvaged = salvage_json_objects(reply, "rows")
            warnings.append(f"Model reply was not valid JSON; kept {len(salvaged)} complete rows")
            rows = extract_k12_rows(
                json.dumps({"rows": salvaged}), state.get("ref_index"), warnings
            )
        return {"rows": rows, "warnings": warnings}

    return node


def _fill(provider: ChatProvider) -> Any:
    def node(state: K12State) -> K12State:
        rows = state.get("rows") or []
        inputs = state["inputs"]
        warnings = list(state.get("warnings") or [])
        extracts = list((state.get("source_extracts") or {}).values())
        warnings.extend(
            fill_missed_sources(
                provider,
                inputs.cluster,
                inputs.pathway,
                rows,
                extracts,
                state.get("ref_index") or {},
            )
        )
        return {"rows": rows, "warnings": warnings}

    return node


def _repair(provider: ChatProvider) -> Any:
    def node(state: K12State) -> K12State:
        rows = state.get("rows") or []
        warnings = list(state.get("warnings") or [])
        warnings.extend(repair_usmo_wording(provider, rows))
        return {"rows": rows, "warnings": warnings}

    return node


def _build(state: K12State) -> K12State:
    inputs = state["inputs"]
    rows = state.get("rows") or []
    built = build_k12_rows(
        rows,
        cluster=inputs.cluster,
        pathway=inputs.pathway,
        cluster_code=inputs.cluster_code or "GEN",
        pathway_code=inputs.pathway_code or "PATH",
        usmo_ids=state.get("usmo_ids") or {},
    )
    extracts = list((state.get("source_extracts") or {}).values())
    certificates = state.get("certificate_extracts") or {}
    links = dict(inputs.source_links)
    return {
        "build": built,
        "errors": generation_errors(links, extracts, certificates, built.rows),
        "summary": completion_summary(links, extracts, certificates, built.rows),
    }


def build_graph(provider: ChatProvider) -> Any:
    """Compile the K-12 graph around one provider. Stages run in a fixed order."""
    builder: StateGraph[K12State, None, K12State, K12State] = StateGraph(K12State)
    builder.add_node("params", _params)
    builder.add_node("extract", _extract(provider))
    builder.add_node("fill", _fill(provider))
    builder.add_node("repair", _repair(provider))
    builder.add_node("build", _build)
    builder.add_edge(START, "params")
    builder.add_edge("params", "extract")
    builder.add_edge("extract", "fill")
    builder.add_edge("fill", "repair")
    builder.add_edge("repair", "build")
    builder.add_edge("build", END)
    return builder.compile()


def run_k12(
    provider: ChatProvider,
    inputs: K12Inputs,
    *,
    source_extracts: Mapping[str, Mapping[str, Any]] | None = None,
    certificate_extracts: Mapping[str, Mapping[str, Any]] | None = None,
    usmo_ids: Mapping[str, str] | None = None,
    evidence: Sequence[str] = (),
) -> K12State:
    """Run the graph and return the final state: built rows, errors, summary, warnings.

    ``source_extracts`` is {source key: extract} from the crawl stage. Nothing is written here.
    """
    initial: K12State = {
        "inputs": inputs,
        "source_extracts": dict(source_extracts or {}),
        "certificate_extracts": dict(certificate_extracts or {}),
        "usmo_ids": dict(usmo_ids or {}),
        "evidence": list(evidence),
        "warnings": [],
    }
    result: K12State = build_graph(provider).invoke(initial)
    return result
