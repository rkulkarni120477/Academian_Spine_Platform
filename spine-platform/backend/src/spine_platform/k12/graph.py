"""K-12 pipeline: params -> extract -> fill -> repair -> build.

The reference wraps these stages in a LangGraph ``StateGraph``. The stages run in a fixed order
with no branching, so this port calls them as plain functions. The stage order and the hard rules
are unchanged:

- Model calls go only through the injected ``ChatProvider``.
- The pipeline returns candidate rows and reports. It writes nothing and sets no status.
- Refs cited by the model resolve only through the index built from the extracts. USMO IDs come
  only from caller-supplied candidates. Nothing here mints an ID or a URI.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from spine_platform.generation.pipeline import ChatProvider
from spine_platform.k12.build import K12Build, build_k12_rows, completion_summary, generation_errors
from spine_platform.k12.fill import fill_missed_sources, repair_usmo_wording
from spine_platform.k12.params import K12Inputs, k12_params_block
from spine_platform.k12.prompt_text import load_prompt
from spine_platform.k12.reference import build_ref_index
from spine_platform.k12.rows import K12ParseError, extract_k12_rows, salvage_json_objects

# The spine guide plus the output contract that the parser in ``rows.py`` reads.
_OUTPUT_CONTRACT = (
    '\nReturn ONLY one JSON object of the form {"rows": [ ... ]}. Each row has exactly these keys: '
    '"k12_subject" (string), "usmo" (one sentence), "objectives" (array of strings, empty when '
    'the USMO has one objective), and "refs" (array of ref codes copied from the input, such as '
    '"TX12"). Never write ids, standard text, URIs or USMO IDs. '
    "Do not write anything outside the JSON."
)


@dataclass
class K12Run:
    """Final state of one pipeline run."""

    build: K12Build
    errors: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def _system_prompt() -> str:
    return load_prompt("k12_usmo_spine_v2") + _OUTPUT_CONTRACT


def run_k12(
    provider: ChatProvider,
    inputs: K12Inputs,
    *,
    source_extracts: Mapping[str, Mapping[str, Any]] | None = None,
    certificate_extracts: Mapping[str, Mapping[str, Any]] | None = None,
    usmo_ids: Mapping[str, str] | None = None,
    evidence: Sequence[str] = (),
) -> K12Run:
    """Run the stages and return built rows, per-source errors, summary and warnings.

    ``source_extracts`` is {source key: extract} from the crawl stage. Nothing is written here.
    """
    extracts = dict(source_extracts or {})
    certificates = dict(certificate_extracts or {})
    ref_index = build_ref_index(extracts, certificates)
    warnings: list[str] = []

    # params
    params = k12_params_block(inputs, evidence, extracts, certificates)

    # extract
    reply = provider.complete(system=_system_prompt(), user=params)
    try:
        rows = extract_k12_rows(reply, ref_index, warnings)
    except K12ParseError:
        # A reply cut off mid-JSON keeps its complete rows; the partial last row is dropped.
        salvaged = salvage_json_objects(reply, "rows")
        warnings.append(f"Model reply was not valid JSON; kept {len(salvaged)} complete rows")
        rows = extract_k12_rows(json.dumps({"rows": salvaged}), ref_index, warnings)

    # fill
    ordered_extracts = list(extracts.values())
    warnings.extend(
        fill_missed_sources(
            provider, inputs.cluster, inputs.pathway, rows, ordered_extracts, ref_index
        )
    )

    # repair
    warnings.extend(repair_usmo_wording(provider, rows))

    # build
    built = build_k12_rows(
        rows,
        cluster=inputs.cluster,
        pathway=inputs.pathway,
        cluster_code=inputs.cluster_code or "GEN",
        pathway_code=inputs.pathway_code or "PATH",
        usmo_ids=dict(usmo_ids or {}),
    )
    links = dict(inputs.source_links)
    return K12Run(
        build=built,
        errors=generation_errors(links, ordered_extracts, certificates, built.rows),
        summary=completion_summary(links, ordered_extracts, certificates, built.rows),
        warnings=[*warnings, *built.warnings],
    )
