"""Reference index and source granularity for K-12 spine calls. Pure functions.

Refs are positional (``TX12`` is the 12th Texas item), so the params block and the
reply parser must compute the same index from the same extracts.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from spine_platform.k12.constants import (
    FLAT_PREFIX,
    PARENT_ONLY_NOTE,
    SOURCE_REF_CODES,
    STANDARD_SOURCES,
    TOPIC_ONLY_NOTE,
)

_PREFIX_BY_SOURCE = {key: prefix for key, prefix, _, _ in STANDARD_SOURCES}


def source_granularity(notes: str) -> str:
    """``parent`` or ``topic`` when the extract says child competencies were not on the page."""
    text = (notes or "").casefold()
    if PARENT_ONLY_NOTE.casefold() in text:
        return "parent"
    if TOPIC_ONLY_NOTE.casefold() in text:
        return "topic"
    return ""


def ok_certificates(credential_extract: Mapping[str, Any] | None) -> list[Mapping[str, Any]]:
    return [
        c for c in (credential_extract or {}).get("credentials") or [] if c.get("status") == "ok"
    ]


def build_ref_index(
    source_extracts: Mapping[str, Mapping[str, Any]] | None,
    certificate_extracts: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """ref -> {prefix, id, text, uri, ...} for every item the spine call can cite.

    ``certificate_extracts`` is {set ref code: extract}; ``CERTB4`` is the 4th objective
    of credential set 2, and its prefix is that set's ``cert__<key>`` column.
    Only extracts with status ``ok`` contribute. Identifiers come from the source
    extract, never minted here.
    """
    index: dict[str, dict[str, Any]] = {}
    for key, extract in (source_extracts or {}).items():
        code = SOURCE_REF_CODES.get(key)
        if not code or extract.get("status") != "ok":
            continue
        for n, item in enumerate(extract.get("items") or [], start=1):
            index[f"{code}{n}"] = {
                "prefix": _PREFIX_BY_SOURCE[key],
                "id": str(item.get("id") or "").strip(),
                "text": str(item.get("text") or "").strip(),
                "uri": "",
                "slice_start": item.get("slice_start"),
                "source_key": key,
            }
    for code, extract in (certificate_extracts or {}).items():
        prefix = f"{FLAT_PREFIX}{extract.get('set_key') or code.lower()}"
        n = 0
        for credential in ok_certificates(extract):
            for item in credential.get("items") or []:
                n += 1
                index[f"{code}{n}"] = {
                    "prefix": prefix,
                    "id": str(item.get("id") or "").strip(),
                    "text": str(item.get("text") or "").strip(),
                    "uri": str(item.get("uri") or credential.get("url") or "").strip(),
                }
    return index
