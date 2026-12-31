"""K-12 call inputs: the user message (params block) and the reply schema. Pure, no model calls.

Ported from the reference ``generation/k12.py`` (``k12_params_block``, ``certificate_source_lines``,
``k12_output_schema``). The reference read these fields from its own Spine ORM row; this port
takes a ``K12Inputs`` value so the backend's Spine model does not need K-12 columns yet.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from spine_platform.k12.constants import (
    CERTIFICATE_REF_CODE,
    SOURCE_REF_CODES,
    STANDARD_SOURCES,
)

GENESIS_NOTE = (
    "DRAFT MODE: no STANDARDS SOURCES or CERTIFICATE SOURCE are given in this call. "
    "Write the USMOs "
    "this K12 Pathway needs from the inputs above, grouped under the K12 Subjects the "
    "pathway naturally "
    "has. Do not pad with near-duplicate USMOs. The October 20 writing rules still "
    "apply, including "
    "one principal action and no rewriting of 'and' into 'and/or'. These rows are a "
    "draft: when the "
    "standards pages are read, each extracted standard is unpacked into the USMOs its assessable "
    "parts require, and a draft is kept only when it teaches the same skill at the same demand. "
    "Every row's refs is an empty list."
)

SOURCE_LINK_KEYS: tuple[str, ...] = tuple(source[0] for source in STANDARD_SOURCES)


@dataclass(frozen=True)
class K12Inputs:
    """Form inputs for one K-12 spine. ``sets`` holds the standards/credential sets in order.

    Each set is a mapping with ``foundation_standards``, ``target_credentials`` and
    ``credential_blueprint`` (blank strings allowed).
    """

    cluster: str = ""
    cluster_code: str = ""
    sub_cluster: str = ""
    pathway: str = ""
    pathway_code: str = ""
    sets: Sequence[Mapping[str, str]] = field(default_factory=tuple)
    source_links: Mapping[str, str] = field(default_factory=dict)


def _g(value: str | None, default: str = "(none)") -> str:
    return (value or "").strip() or default


def _item_line(ref: str, item: Mapping[str, Any]) -> str:
    return (
        f"- ref: {ref} | id: {item.get('id') or ''} | group: {item.get('group') or ''} | "
        f"text: {item.get('text') or ''}"
    )


def _ok_credentials(extract: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return [c for c in extract.get("credentials") or [] if c.get("status") == "ok"]


def certificate_source_lines(
    certificate_extracts: Mapping[str, Mapping[str, Any]] | None,
) -> list[str]:
    """One CERTIFICATE SOURCE section per credential set, from its validated pages."""
    lines: list[str] = []
    for code, extract in (certificate_extracts or {}).items():
        label = extract.get("set_label") or code
        lines += ["", f"=== CERTIFICATE SOURCE: {label} (refs {code}1, {code}2, ...) ==="]
        credentials = _ok_credentials(extract)
        if not credentials:
            lines.append(
                f"No objectives were found on a live official page for {label}. Cite no "
                f"{code} refs."
            )
            continue
        n = 0
        for credential in credentials:
            issuer = credential.get("issuer") or ""
            exam = credential.get("exam_code") or ""
            lines.append(
                f"CERTIFICATE: {credential.get('name') or ''}"
                + (f" | issuer: {issuer}" if issuer else "")
                + (f" | exam code: {exam}" if exam else "")
            )
            lines.append("PAGE EXTRACT status=ok (verified live page)")
            for item in credential.get("items") or []:
                n += 1
                lines.append(_item_line(f"{code}{n}", item))
    return lines


def k12_params_block(
    inputs: K12Inputs,
    evidence_excerpts: Sequence[str] = (),
    source_extracts: Mapping[str, Mapping[str, Any]] | None = None,
    certificate_extracts: Mapping[str, Mapping[str, Any]] | None = None,
    *,
    genesis: bool = False,
) -> str:
    """User message for the K12 call: form inputs, source URLs, and cleaned page extracts.

    Extracts are produced before this call; this function never fetches pages. Every extract
    item carries a ref; the model cites refs and the system copies id, text and (for
    certificates) the verified URI into the row. ``genesis`` leaves the sources out.
    """
    extras = [e.strip() for e in evidence_excerpts if e and e.strip()]
    sets = list(inputs.sets)
    lines = [
        f"K12_CLUSTER: {_g(inputs.cluster)}",
        f"CLUSTER_CODE: {_g(inputs.cluster_code)}",
        f"SUB_CLUSTER: {_g(inputs.sub_cluster, '(n/a)')}",
        f"K12_PATHWAY: {_g(inputs.pathway)}",
        f"PATHWAY_CODE: {_g(inputs.pathway_code)}",
    ]
    lines.append(
        f"STANDARDS & CREDENTIALS ({len(sets)} set{'s' if len(sets) != 1 else ''}):"
        if sets
        else "STANDARDS & CREDENTIALS: (none)"
    )
    for n, item in enumerate(sets, start=1):
        lines.append(f"  {n}) FOUNDATION_STANDARDS: {_g(item.get('foundation_standards'))}")
        lines.append(f"     TARGET_CREDENTIAL(S): {_g(item.get('target_credentials'))}")
        lines.append(f"     CREDENTIAL_BLUEPRINT(S): {_g(item.get('credential_blueprint'))}")
    lines.append(f"EVIDENCE: {' | '.join(extras)}" if extras else "EVIDENCE: (none)")
    lines.append("")
    if genesis:
        lines.append(GENESIS_NOTE)
        return "\n".join(lines) + "\n"
    lines.append("STANDARDS SOURCES:")
    for key, _prefix, label, _ in STANDARD_SOURCES:
        url = (inputs.source_links.get(key) or "").strip()
        code = SOURCE_REF_CODES[key]
        lines.append(f"=== {label} (refs {code}1, {code}2, ...) ===")
        if not url:
            lines.append("URL: (not provided). This source has no items; cite none of its refs.")
            continue
        lines.append(f"URL: {url}")
        extract = (source_extracts or {}).get(key)
        status = str((extract or {}).get("status") or "failed")
        if not extract or status != "ok":
            lines.append(
                f"PAGE EXTRACT status={status}. This source has no items; cite none of its refs."
            )
            continue
        lines.append("PAGE EXTRACT status=ok")
        lines.append(f"document_id: {extract.get('document_id') or ''}")
        for n, item in enumerate(extract.get("items") or [], start=1):
            lines.append(_item_line(f"{code}{n}", item))
    lines.extend(certificate_source_lines(certificate_extracts))
    return "\n".join(lines) + "\n"


def k12_output_schema(
    source_keys: set[str] | None = None, *, certificate: bool = True
) -> dict[str, Any]:
    """Output schema: subject, USMO, objectives, and the refs of the items the row maps.

    The model never writes ids, standard text or URIs. ``source_keys`` and ``certificate``
    only narrow the refs description to the sources that have items.
    """
    codes = [
        SOURCE_REF_CODES[key]
        for key in SOURCE_LINK_KEYS
        if source_keys is None or key in source_keys
    ]
    if certificate:
        codes.append(CERTIFICATE_REF_CODE)
    refs_description = (
        "Refs of the PAGE EXTRACT / CERTIFICATE SOURCE items this USMO maps, at most one "
        "per source "
        "on this row, copied exactly from the 'ref:' values in the input"
        + (f" (prefixes: {', '.join(codes)})" if codes else "")
        + ". The same ref may be cited on every USMO unpacked from that standard. "
        "Empty list when no item fits."
    )
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["rows"],
        "properties": {
            "rows": {
                "type": "array",
                "description": "One row per USMO, grouped by K12 Subject",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["k12_subject", "usmo", "objectives", "refs"],
                    "properties": {
                        "k12_subject": {
                            "type": "string",
                            "description": "K12 Subject; the same exact name for every "
                            "USMO in that subject",
                        },
                        "usmo": {
                            "type": "string",
                            "description": (
                                "One-sentence USMO that starts with a verb from the "
                                "Bloom's verb table, "
                                "assesses one cognitive level, and follows every Writing USMOs rule"
                            ),
                        },
                        "objectives": {
                            "type": "array",
                            "description": (
                                "Only when the USMO names two or more objectives: one "
                                "complete verb-led "
                                "statement per objective, in the USMO's order. Empty "
                                "list when the USMO "
                                "has a single objective."
                            ),
                            "items": {"type": "string"},
                        },
                        "refs": {
                            "type": "array",
                            "description": refs_description,
                            "items": {"type": "string"},
                        },
                    },
                },
            }
        },
    }
