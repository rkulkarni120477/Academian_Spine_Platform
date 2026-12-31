"""Build K-12 rows, per-source errors and the completion note. Pure: no DB, no model calls.

Ported from the reference ``generation/k12.py`` (``build_k12_rows``, ``generation_errors``,
``completion_summary``, ``source_disposition``). Differences from the reference, by policy:

- ``usmo_id`` is never minted. It comes only from ``usmo_ids`` (registry candidates supplied by
  the caller). With no candidate the field is blank and a warning is recorded.
- Every ``*_uri`` is blank. URIs are entered by the SME, never produced by generation.
- Nothing here touches an ORM object. The caller decides how rows are stored.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from spine_platform.k12.assessment import assessability, norm_requirement, usmo_quality_issues
from spine_platform.k12.constants import FLAT_PREFIX, STANDARD_SOURCES
from spine_platform.k12.reference import ok_certificates, source_granularity
from spine_platform.k12.rows import K12_FIELD_KEYS, _full_stop, _objectives

_DIRECT_EVIDENCE_FLAGS = ("competency_aligned", "action_aligned", "demand_aligned", "scope_aligned")
_CERT_FIELDS = ("id", "text", "uri")


@dataclass(frozen=True)
class K12Build:
    """Rows in the shape the DRAFT writer stores, plus warnings for anything left blank."""

    rows: list[dict[str, Any]]
    warnings: list[str] = field(default_factory=list)


def _usmo_key(text: str) -> str:
    return " ".join(str(text or "").lower().split())


def _split_flat(name: str) -> tuple[str, str]:
    """``cert__<set>_<field>`` -> (``cert__<set>``, field)."""
    return name[: name.rfind("_")], name[name.rfind("_") + 1 :]


def _keep_pairs(fields: dict[str, Any]) -> None:
    """An id and its text are stored together or not at all."""
    prefixes = [prefix for _, prefix, _, _ in STANDARD_SOURCES]
    prefixes += sorted(
        {
            _split_flat(k)[0]
            for k in fields
            if k.startswith(FLAT_PREFIX) and k.endswith(("_id", "_text"))
        }
    )
    for prefix in prefixes:
        item_id = str(fields.get(f"{prefix}_id") or "").strip()
        text = str(fields.get(f"{prefix}_text") or "").strip()
        if bool(item_id) != bool(text):
            fields[f"{prefix}_id"] = ""
            fields[f"{prefix}_text"] = ""


def build_k12_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    cluster: str,
    pathway: str,
    cluster_code: str = "GEN",
    pathway_code: str = "PATH",
    usmo_ids: Mapping[str, str] | None = None,
) -> K12Build:
    """Turn parsed rows into storable row dicts.

    Each input row carries ``k12_subject``, ``usmo``, ``usmo_objectives`` (or ``objectives``),
    ``refs`` and the ``<prefix>_id/_text/_relationship`` fields already resolved from the
    extracts. A blank USMO is dropped. ``usmo_ids`` maps USMO text to a registry ID.
    """
    cluster_code = (cluster_code or "").strip() or "GEN"
    pathway_code = (pathway_code or "").strip() or "PATH"
    registry = {_usmo_key(text): ident for text, ident in (usmo_ids or {}).items() if ident}
    warnings: list[str] = []
    built: list[dict[str, Any]] = []
    for raw in rows:
        usmo = _full_stop(raw.get("usmo"))
        if not usmo:
            warnings.append("A row with a blank USMO was dropped")
            continue
        order = len(built) + 1
        fields: dict[str, Any] = {key: "" for key in K12_FIELD_KEYS}
        for key in K12_FIELD_KEYS:
            if key.endswith("_uri"):
                continue
            fields[key] = str(raw.get(key) or "")
        for key, value in raw.items():
            if key.startswith(FLAT_PREFIX) and not key.endswith("_uri"):
                fields[key] = str(value or "")
        _keep_pairs(fields)

        certificates: dict[str, dict[str, str]] = {}
        plain: dict[str, Any] = {}
        for name, value in fields.items():
            if name.startswith(FLAT_PREFIX):
                set_key, part = _split_flat(name)
                if part in _CERT_FIELDS:
                    certificates.setdefault(set_key, {"id": "", "text": "", "uri": ""})[part] = str(
                        value or ""
                    ).strip()
                    continue
                if part == "relationship":
                    plain[name] = value
                continue
            plain[name] = value
        certificates = {key: value for key, value in certificates.items() if any(value.values())}

        usmo_id = registry.get(_usmo_key(usmo), "")
        if not usmo_id:
            warnings.append(
                f"Row {order}: no registry USMO ID exists for this USMO; usmo_id left blank"
            )
        plain["usmo_id"] = usmo_id
        built.append(
            {
                "course_id_national": f"K12-{cluster_code}-{pathway_code}-{order:03d}",
                "national_cluster": cluster,
                "national_pathway": pathway,
                "competency_domain": str(raw.get("k12_subject") or "").strip()[:255],
                "national_skill_statement": usmo,
                "usmo_id": usmo_id,
                "usmo_objectives": _objectives(
                    raw.get("usmo_objectives", raw.get("objectives")), usmo
                ),
                "k12_fields": plain,
                "certificates": certificates,
            }
        )
    return K12Build(rows=built, warnings=warnings)


def _direct_evidence_ok(evidence: Any) -> bool:
    """A direct mapping must record each evidence flag and a rationale.

    Confidence is not evidence.
    """
    if not isinstance(evidence, Mapping):
        return False
    if not str(evidence.get("rationale") or "").strip():
        return False
    if (
        not str(evidence.get("source_id") or "").strip()
        and not str(evidence.get("source_text") or "").strip()
    ):
        return False
    return all(evidence.get(flag) is True for flag in _DIRECT_EVIDENCE_FLAGS)


def _cited(row: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    found: list[tuple[str, str, str]] = []
    for _key, prefix, _label, _uri in STANDARD_SOURCES:
        text = str(row.get(f"{prefix}_text") or "").strip()
        item_id = str(row.get(f"{prefix}_id") or "").strip()
        if text and item_id:
            found.append((prefix, item_id, text))
    return found


def source_disposition(
    rows: Sequence[Mapping[str, Any]],
    prefix: str,
    items: Sequence[Mapping[str, Any]],
) -> dict[str, int]:
    """Count linked, equivalent, verified, review, unprocessed and excluded items for one source.

    A stored ``direct`` relationship without alignment evidence stays requiring review.
    """
    counts = {
        "linked": 0,
        "equivalent": 0,
        "verified_direct": 0,
        "requiring_review": 0,
        "unprocessed": 0,
        "excluded": 0,
    }
    for item in items:
        text = str(item.get("text") or "")
        item_id = str(item.get("id") or "").strip()
        relevance = str(item.get("relevance") or "core")
        status = assessability(text)
        citing = [
            row for row in rows if item_id and str(row.get(f"{prefix}_id") or "").strip() == item_id
        ]
        identical = False
        if not citing and prefix and text.strip():
            wanted = norm_requirement(text)
            if wanted:
                for row in rows:
                    if any(
                        row_prefix == prefix and norm_requirement(row_text) == wanted
                        for row_prefix, _row_id, row_text in _cited(row)
                    ):
                        citing.append(row)
                        identical = True
        if not citing:
            if status == "not_assessable" or relevance == "supporting":
                counts["excluded"] += 1
            else:
                counts["unprocessed"] += 1
            continue
        verified = any(
            str(row.get(f"{prefix}_relationship") or "").strip().lower() == "direct"
            and _direct_evidence_ok(row.get(f"{prefix}_alignment"))
            and str(row.get("usmo") or "").strip()
            and not usmo_quality_issues(str(row.get("usmo") or ""))[0]
            for row in citing
        )
        counts["equivalent" if identical else "linked"] += 1
        counts["verified_direct" if verified else "requiring_review"] += 1
    return counts


def disposition_message(label: str, total: int, counts: Mapping[str, int]) -> str:
    return (
        f"{label}: {total} extracted. "
        f"{counts['linked']} linked to a row. "
        f"{counts['equivalent']} represented by equivalent text. "
        f"{counts['verified_direct']} verified direct. "
        f"{counts['requiring_review']} requiring review. "
        f"{counts['unprocessed']} unprocessed applicable. "
        f"{counts['excluded']} excluded."
    )


def generation_errors(
    source_links: Mapping[str, str],
    source_extracts: Sequence[Mapping[str, Any]],
    certificate_extracts: Mapping[str, Mapping[str, Any]] | None,
    rows: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Why each entered source (and the certificate) gave this version no data, for the UI."""
    by_key = {str(e.get("source_key") or ""): e for e in source_extracts}
    errors: list[dict[str, Any]] = []
    for key, prefix, label, _uri in STANDARD_SOURCES:
        url = str(source_links.get(key) or "").strip()
        if not url:
            continue
        extract = by_key.get(key)
        base = {"source": key, "label": label, "url": url}
        if extract is None:
            errors.append(
                {
                    **base,
                    "kind": "not_read",
                    "message": f"{label} URL was not read (time budget used).",
                }
            )
            continue
        status = extract.get("status")
        notes = str(extract.get("notes") or "").strip()
        read_url = extract.get("url") or url
        if read_url != url:
            base["read_url"] = read_url
        if extract.get("method") == "timeout":
            errors.append(
                {
                    **base,
                    "kind": "timeout",
                    "message": f"{label} page took too long to read. {notes}".strip(),
                }
            )
        elif status == "failed":
            errors.append(
                {
                    **base,
                    "kind": "unreadable",
                    "message": (
                        f"{label} URL could not be opened or read; check the link. {notes}".strip()
                    ),
                }
            )
        elif status != "ok" or not extract.get("items"):
            level = source_granularity(notes)
            if level == "parent":
                errors.append(
                    {
                        **base,
                        "kind": "parent_only",
                        "message": f"{label}: parent or summary page only. "
                        f"Child competencies were not in "
                        f"this document. {notes}".strip(),
                    }
                )
            elif level == "topic":
                errors.append(
                    {
                        **base,
                        "kind": "topic_only",
                        "message": (
                            f"{label}: the page lists topics, not competencies. {notes}".strip()
                        ),
                    }
                )
            else:
                errors.append(
                    {
                        **base,
                        "kind": "no_standards",
                        "message": (
                            f"{label} page opened but lists no standards "
                            f"(wrong page, menu, or login wall). {notes}".strip()
                        ),
                    }
                )
        else:
            failed = int(extract.get("failed_parts") or 0) + int(extract.get("cut_off_parts") or 0)
            if failed:
                errors.append(
                    {
                        **base,
                        "kind": "partial",
                        "items_read": len(extract["items"]),
                        "message": (
                            f"{label}: {failed} of {extract.get('parts') or '?'} parts of the "
                            "document were not fully extracted; some standards may be missing."
                        ),
                    }
                )
            total = len(extract["items"])
            counts = source_disposition(rows, prefix, extract["items"])
            message = disposition_message(label, total, counts)
            if counts["linked"] == 0 and counts["equivalent"] == 0:
                errors.append(
                    {
                        **base,
                        "kind": "no_match",
                        "items_read": total,
                        "items_mapped": 0,
                        "message": message,
                    }
                )
            elif counts["requiring_review"] or counts["unprocessed"]:
                errors.append(
                    {
                        **base,
                        "kind": "coverage",
                        "items_read": total,
                        "items_mapped": counts["linked"] + counts["equivalent"],
                        "message": message,
                    }
                )
    for code, cert in (certificate_extracts or {}).items():
        label = str(cert.get("set_label") or "Certificate")
        if cert.get("status") == "ok" and cert.get("problems"):
            errors.append(
                {
                    "source": str(cert.get("set_key") or code),
                    "label": label,
                    "url": "",
                    "kind": "partial",
                    "message": f"{label}: some parts of the blueprint were not fully extracted; "
                    "some objectives may be "
                    f"missing. {' '.join(cert['problems'])}",
                }
            )
        if cert.get("status") not in (None, "ok", "none"):
            errors.append(
                {
                    "source": str(cert.get("set_key") or code),
                    "label": label,
                    "url": "",
                    "kind": str(cert.get("status")),
                    "message": (
                        f"{label}: {cert.get('notes') or 'certificate objectives not found.'}"
                    ),
                    "attempts": [
                        {"url": a.get("url", ""), "reason": a.get("reason", "")}
                        for a in cert.get("checked") or []
                        if not a.get("ok")
                    ],
                }
            )
    return errors


def completion_summary(
    source_links: Mapping[str, str],
    source_extracts: Sequence[Mapping[str, Any]],
    certificate_extracts: Mapping[str, Mapping[str, Any]] | None,
    rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """One computed note: USMO count, mappings, and sources that are not child-level.

    Built from the extracts and the rows. The model does not write it.
    """
    count = len(rows)
    lines = [f"{count} USMO{'s' if count != 1 else ''}."]
    gaps: list[str] = []
    by_key = {str(extract.get("source_key") or ""): extract for extract in source_extracts}

    def describe(
        label: str, prefix: str, extract: Mapping[str, Any] | None, *, linked: bool
    ) -> None:
        if extract is None:
            if linked:
                gaps.append(f"{label} was not read.")
            return
        notes = str(extract.get("notes") or "")
        level = source_granularity(notes)
        items = list(extract.get("items") or [])
        status = extract.get("status")
        if level == "parent" and not items:
            gaps.append(
                f"{label} is a parent or summary page; child competencies were not in the document."
            )
            return
        if level == "topic" and not items:
            gaps.append(f"{label} lists topics, not competencies.")
            return
        if status != "ok" or not items:
            gaps.append(f"{label} has no extracted standards.")
            return
        total = len(items)
        counts = source_disposition(rows, prefix, items)
        lines.append(disposition_message(label, total, counts))
        if counts["unprocessed"]:
            gaps.append(
                f"{label} has {counts['unprocessed']} unprocessed applicable requirement"
                f"{'s' if counts['unprocessed'] != 1 else ''}."
            )
        if counts["requiring_review"]:
            gaps.append(
                f"{label} has {counts['requiring_review']} requiring review. "
                "A requires_review relationship is not a verified direct alignment."
            )
        if counts["excluded"]:
            gaps.append(
                f"{label} has {counts['excluded']} excluded supporting or non-assessable item"
                f"{'s' if counts['excluded'] != 1 else ''}."
            )
        if level == "parent":
            gaps.append(
                f"{label} is marked parent or summary level; its extracted items need SME review."
            )

    for key, prefix, label, _uri in STANDARD_SOURCES:
        if not str(source_links.get(key) or "").strip():
            continue
        describe(label, prefix, by_key.get(key), linked=True)

    for code, cert in (certificate_extracts or {}).items():
        if cert.get("status") in (None, "none"):
            continue
        label = str(cert.get("set_label") or "Certificate")
        items = [
            item for credential in ok_certificates(cert) for item in credential.get("items") or []
        ]
        extract = {**cert, "items": items or list(cert.get("items") or [])}
        prefix = f"{FLAT_PREFIX}{cert.get('set_key') or str(code).lower()}"
        describe(label, prefix, extract, linked=True)

    if gaps:
        lines.append("Unresolved: " + " ".join(gaps))
        lines.append(
            "SME review is still required. Unread, parent-level, topic-level, or partly covered "
            "sources "
            "are listed above."
        )
    else:
        lines.append("Every extracted item is on a USMO. Alignments still need SME review.")
    return {
        "source": "summary",
        "label": "Completion",
        "url": "",
        "kind": "summary",
        "message": " ".join(lines),
    }
