"""Model passes that attach uncited standards to rows and repair USMO wording.

Ported from the reference ``generation/k12.py`` (``fill_missed_sources``, ``repair_usmo_wording``).
The reference called a Stride client with a JSON schema; this port takes any ``ChatProvider``
(``complete(system=, user=) -> str``) and asks for JSON in the prompt. Every model reply is
checked in code before it changes a row: refs must come from the call, ids and texts come from
the extract, and a USMO that fails the wording checks is not kept.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from spine_platform.k12.assessment import (
    assessability,
    repair_rejected,
    standards_text_for_fields,
    usmo_quality_issues,
)
from spine_platform.k12.constants import (
    CERTIFICATE_REF_CODE,
    FLAT_PREFIX,
    SOURCE_REF_CODES,
    STANDARD_SOURCES,
)
from spine_platform.k12.prompt_text import load_prompt
from spine_platform.k12.rows import _full_stop, _objectives

_MODEL_FIELD_KEYS: tuple[str, ...] = tuple(
    key
    for _, prefix, _, _ in STANDARD_SOURCES
    for key in (f"{prefix}_id", f"{prefix}_text", f"{prefix}_uri", f"{prefix}_relationship")
)
_PREFIX_BY_SOURCE = {key: prefix for key, prefix, _, _ in STANDARD_SOURCES}

_FILL_MAX_NEW_ROWS = 40  # per source per pass; a later pass continues what is still uncited
_FILL_MAX_PASSES = 3  # hard stop so a source that never clears cannot loop
_FILL_MIN_SECONDS = 45
_REPAIR_MIN_SECONDS = _FILL_MIN_SECONDS


class TextProvider(Protocol):
    def complete(self, *, system: str, user: str) -> str: ...


def _pathway_system(name: str) -> str:
    """Load a system prompt and fill its ``{pathway_scope}`` and ``{unpack_shape}`` slots."""
    return (
        load_prompt(name)
        .replace("{pathway_scope}", load_prompt("pathway_scope"))
        .replace("{unpack_shape}", load_prompt("unpack_shape"))
    )


def _json_object(text: str) -> dict[str, Any]:
    """Parse the model's JSON object. Code fences are stripped. Anything else raises ValueError."""
    body = str(text or "").strip()
    body = re.sub(r"^```(?:json)?\s*|\s*```$", "", body)
    payload = json.loads(body)
    if not isinstance(payload, dict):
        raise ValueError("model reply is not a JSON object")
    return payload


def _cert_extract_key(key: str) -> bool:
    prefix = CERTIFICATE_REF_CODE
    return key == "certificate" or (
        key.startswith(prefix) and key[len(prefix) :].isalpha() and key[len(prefix) :].isupper()
    )


def _label_for(extract: Mapping[str, Any]) -> str:
    named = str(extract.get("set_label") or extract.get("label") or "").strip()
    if named:
        return named
    source_key = str(extract.get("source_key") or "")
    labels = {key: label for key, _, label, _ in STANDARD_SOURCES}
    return labels.get(source_key, source_key)


def missed_items(
    rows: Sequence[Mapping[str, Any]], extract: Mapping[str, Any]
) -> tuple[str, str, list[tuple[str, Mapping[str, Any]]]]:
    """(ref code, column prefix, [(ref, item)] that no row cites) for one ok source.

    Certificate extracts keep the same ``CERTA1`` numbering as the reference index.
    An objective already stored on that certificate's column is not offered again.
    """
    key = str(extract.get("source_key") or "")
    used = {str(ref) for row in rows for ref in row.get("refs") or []}
    if _cert_extract_key(key):
        if extract.get("status") != "ok":
            return "", "", []
        prefix = f"{FLAT_PREFIX}{extract.get('set_key') or key.lower()}"
        taken_ids = {str(row.get(f"{prefix}_id") or "").strip() for row in rows}
        taken_ids.discard("")
        missed: list[tuple[str, Mapping[str, Any]]] = []
        number = 0
        for credential in extract.get("credentials") or []:
            if credential.get("status") not in (None, "ok"):
                continue
            for item in credential.get("items") or []:
                number += 1
                ref = f"{key}{number}"
                item_id = str(item.get("id") or "").strip()
                if ref in used or (item_id and item_id in taken_ids):
                    continue
                missed.append((ref, item))
        return key, prefix, missed
    code = SOURCE_REF_CODES.get(key)
    if not code or extract.get("status") != "ok":
        return "", "", []
    items = [(f"{code}{n}", item) for n, item in enumerate(extract.get("items") or [], start=1)]
    return code, _PREFIX_BY_SOURCE[key], [(ref, item) for ref, item in items if ref not in used]


def _fill_one_source(
    provider: TextProvider,
    cluster: str,
    pathway: str,
    rows: Sequence[Mapping[str, Any]],
    label: str,
    prefix: str,
    missed: Sequence[tuple[str, Mapping[str, Any]]],
    blank_usmo: bool = False,
) -> dict[str, Any]:
    open_rows = [
        f"- row {n}: [{row.get('k12_subject') or ''}] {row['usmo']}"
        + (f" | objectives: {'; '.join(row['objectives'])}" if row.get("objectives") else "")
        for n, row in enumerate(rows, start=1)
        if not row.get(f"{prefix}_id") and not row.get(f"{prefix}_text")
    ]
    taken = [f"- {row['usmo']}" for row in rows]
    user = (
        f"K12 Cluster: {cluster or ''}\nK12 Pathway: {pathway or ''}\n\n"
        f"SOURCE: {label}. These items were read from the URL the user entered and no row "
        "cites them:\n"
        + "\n".join(
            f"- ref: {ref} | {item.get('relevance') or 'core'} | id: {item.get('id') or ''} | "
            f"text: {item.get('text') or ''}"
            for ref, item in missed
        )
        + f"\n\nROWS with an empty {label} column (match an item to one of these by row number):\n"
        + ("\n".join(open_rows) or "(none)")
        + "\n\nEXISTING USMOS (a new row must not repeat one):\n"
        + "\n".join(taken)
        + '\n\nReturn only a JSON object: {"matches": [{"row": int, "ref": str}], '
        '"new_rows": [{"k12_subject": str, "usmo": str, "objectives": [str], "ref": str}]}. '
        "When usmo is not required, use an empty string."
    )
    system = _pathway_system("fill_structure_system" if blank_usmo else "fill_system")
    if blank_usmo:
        user += " usmo is an empty string."
    return _json_object(provider.complete(system=system, user=user))


def _apply_fill_reply(
    rows: list[dict[str, Any]],
    prefix: str,
    reply: Mapping[str, Any],
    window: Sequence[tuple[str, Mapping[str, Any]]],
    ref_index: Mapping[str, Mapping[str, str]],
    seen_usmos: set[str],
    blank_usmo: bool,
    *,
    added_so_far: int,
) -> tuple[set[str], int, int, dict[str, int]]:
    """Accept matches and new rows from one window. Links do not use the new-row cap."""
    allowed = {ref for ref, _item in window}
    core = {ref for ref, item in window if (item.get("relevance") or "core") == "core"}
    accepted: set[str] = set()
    skipped: dict[str, int] = {}
    matched = added = 0

    def _skip(reason: str) -> None:
        skipped[reason] = skipped.get(reason, 0) + 1

    for match in reply.get("matches") or []:
        ref = re.sub(r"\s+", "", str(match.get("ref") or "")).upper()
        n = match.get("row")
        if ref not in allowed or not isinstance(n, int) or not 1 <= n <= len(rows):
            _skip("not in this selection")
            continue
        if assessability(str(ref_index.get(ref, {}).get("text") or "")) == "not_assessable":
            _skip("not assessable")
            continue
        row = rows[n - 1]
        if row.get(f"{prefix}_id") or row.get(f"{prefix}_text"):
            _skip("row already has this source")
            continue
        row[f"{prefix}_id"] = ref_index[ref]["id"]
        row[f"{prefix}_text"] = ref_index[ref]["text"]
        row[f"{prefix}_relationship"] = "requires_review"
        row.setdefault("refs", []).append(ref)
        allowed.discard(ref)
        accepted.add(ref)
        matched += 1
    for new in reply.get("new_rows") or []:
        ref = re.sub(r"\s+", "", str(new.get("ref") or "")).upper()
        usmo = "" if blank_usmo else _full_stop(new.get("usmo"))
        usmo_key = " ".join(usmo.lower().split())
        if ref not in allowed:
            _skip("not in this selection")
            continue
        if ref not in core:
            _skip("not a core item")
            continue
        if not blank_usmo and not usmo:
            _skip("empty USMO")
            continue
        if not blank_usmo and usmo_key in seen_usmos:
            _skip("duplicate USMO")
            continue
        if assessability(str(ref_index.get(ref, {}).get("text") or "")) == "not_assessable":
            _skip("not assessable")
            continue
        if added_so_far + added >= _FILL_MAX_NEW_ROWS:
            _skip("new-row limit for this pass")
            continue
        new_row: dict[str, Any] = {
            "k12_subject": str(new.get("k12_subject") or "").strip(),
            "usmo": usmo,
        }
        new_row.update({key: "" for key in _MODEL_FIELD_KEYS})
        new_row[f"{prefix}_id"] = ref_index[ref]["id"]
        new_row[f"{prefix}_text"] = ref_index[ref]["text"]
        new_row[f"{prefix}_relationship"] = "requires_review"
        new_row["refs"] = [ref]
        new_row["usmo_objectives"] = _objectives(new.get("objectives"), usmo)
        last = max(
            (
                i
                for i, existing in enumerate(rows)
                if existing.get("k12_subject") == new_row["k12_subject"]
            ),
            default=len(rows) - 1,
        )
        rows.insert(last + 1, new_row)
        seen_usmos.add(usmo_key)
        accepted.add(ref)
        added += 1
    return accepted, matched, added, skipped


def fill_missed_sources(
    provider: TextProvider,
    cluster: str,
    pathway: str,
    rows: list[dict[str, Any]],
    source_extracts: Sequence[Mapping[str, Any]],
    ref_index: Mapping[str, Mapping[str, str]],
    *,
    seconds_left: float | None = None,
    blank_usmo: bool = False,
    max_passes: int = _FILL_MAX_PASSES,
) -> list[str]:
    """Map uncited source items onto rows, then say what is still unprocessed.

    Each pass may add at most ``_FILL_MAX_NEW_ROWS`` rows per source. Further passes continue
    only while a pass still attaches or adds rows, and never more than ``max_passes``. Items left
    after that limit are reported, not treated as covered. ``rows`` is changed in place.
    """
    if seconds_left is not None and seconds_left < _FILL_MIN_SECONDS:
        return (
            ["Skipped the missed-source pass: not enough time left."]
            if any(missed_items(rows, e)[2] for e in source_extracts)
            else []
        )
    notes: list[str] = []
    seen_usmos = {" ".join(row["usmo"].lower().split()) for row in rows}
    passes = max(1, int(max_passes))
    held_reported: set[str] = set()
    pass_log: list[dict[str, Any]] = []
    for pass_number in range(passes):
        jobs = []
        for extract in source_extracts:
            _code, prefix, missed = missed_items(rows, extract)
            if not missed:
                continue
            label = _label_for(extract)
            held_refs = [
                ref
                for ref, item in missed
                if assessability(str(item.get("text") or "")) == "not_assessable"
            ]
            held = set(held_refs)
            usable = [pair for pair in missed if pair[0] not in held]
            if held_refs and label not in held_reported:
                held_reported.add(label)
                notes.append(
                    f"{label}: {len(held_refs)} non-assessable item(s) were held out of USMO rows "
                    f"({', '.join(held_refs[:8])})."
                )
            if usable:
                jobs.append((label, prefix, usable))
        if not jobs:
            break
        progress = False
        for label, prefix, missed in jobs:
            pending = list(missed)
            matched = added = 0
            skipped: dict[str, int] = {}
            while pending and added < _FILL_MAX_NEW_ROWS:
                window = pending[: _FILL_MAX_NEW_ROWS - added]
                try:
                    reply = _fill_one_source(
                        provider,
                        cluster,
                        pathway,
                        list(rows),
                        label,
                        prefix,
                        window,
                        blank_usmo,
                    )
                    accepted, got_matched, got_added, window_skipped = _apply_fill_reply(
                        rows,
                        prefix,
                        reply,
                        window,
                        ref_index,
                        seen_usmos,
                        blank_usmo,
                        added_so_far=added,
                    )
                except Exception:
                    notes.append(
                        f"{label}: the missed-source pass failed; {len(pending)} items stay "
                        "unprocessed."
                    )
                    break
                matched += got_matched
                added += got_added
                for reason, count in window_skipped.items():
                    skipped[reason] = skipped.get(reason, 0) + count
                if accepted:
                    pending = [pair for pair in pending if pair[0] not in accepted]
                else:
                    pending = pending[len(window) :]
            if matched or added:
                progress = True
                note = (
                    f"{label}: missed-source pass linked {matched} items to existing rows "
                    f"and added {added} rows."
                )
                if skipped:
                    detail = ", ".join(
                        f"{count} {reason}" for reason, count in sorted(skipped.items())
                    )
                    note += f" Skipped {detail}."
                notes.append(note)
            pass_log.append(
                {
                    "pass": pass_number + 1,
                    "label": label,
                    "linked": matched,
                    "added": added,
                    "skipped": dict(skipped),
                }
            )
        if not progress:
            break
    remaining: list[tuple[str, list[str]]] = []
    for extract in source_extracts:
        _code, _prefix, missed = missed_items(rows, extract)
        assessable_left = [
            ref
            for ref, item in missed
            if (item.get("relevance") or "core") == "core"
            and assessability(str(item.get("text") or "")) != "not_assessable"
        ]
        if assessable_left:
            remaining.append((_label_for(extract), assessable_left))
    if remaining:
        shown = " ".join(
            f"{label}: {len(refs)} applicable item(s) still unprocessed ({', '.join(refs[:8])})."
            for label, refs in remaining
        )
        by_pass: list[str] = []
        for entry in pass_log:
            skipped = entry["skipped"]
            skip_text = ""
            if skipped:
                skip_text = "; skipped " + ", ".join(
                    f"{count} {reason}" for reason, count in sorted(skipped.items())
                )
            by_pass.append(
                f"pass {entry['pass']} {entry['label']}: linked {entry['linked']}, "
                f"added {entry['added']}{skip_text}"
            )
        notes.append(
            "Missed-source recovery stopped. "
            f"Limit: {passes} pass(es), {_FILL_MAX_NEW_ROWS} new rows per source per pass. "
            + shown
            + (" Fill accounting: " + ". ".join(by_pass) + "." if by_pass else "")
        )
        capacity = passes * _FILL_MAX_NEW_ROWS
        for label, refs in remaining:
            count = len(refs)
            recoverable = min(count, capacity)
            notes.append(
                f"{label}: {count} assessable core requirements remain after non-assessable items "
                f"were held out. This run cannot recover more under the current limit. One further "
                f"bounded run of {passes} passes and {_FILL_MAX_NEW_ROWS} new rows per pass could "
                f"recover {recoverable}. {count - recoverable} would remain after that run."
            )
    return notes


_REPAIR_MAX_ROWS = 60


def repair_usmo_wording(
    provider: TextProvider, rows: list[dict[str, Any]], *, seconds_left: float | None = None
) -> list[str]:
    """One model call that rewrites USMOs breaking the wording rules; ``rows`` changed in place.

    A rewrite is kept only when it passes the same checks as the original (no lower demand, no
    changed source verb, no invented law or setting) and does not repeat another row's USMO.
    """
    broken = []
    for n, row in enumerate(rows, start=1):
        source = standards_text_for_fields(row) or str(row.get("standards") or "")
        semantic, review = usmo_quality_issues(row["usmo"], source)
        if semantic or review:
            broken.append((n, row, source, semantic, review))
    if not broken:
        return []
    if seconds_left is not None and seconds_left < _REPAIR_MIN_SECONDS:
        return [f"{len(broken)} USMOs break the wording rules; no time left to rewrite them."]
    user = "Rewrite these USMOs. Use the source text. Do not invent a requirement:\n" + "\n".join(
        f"- row {n}: {row['usmo']}  (problem: {'; '.join(review + semantic)})"
        f"  source: {source or '(no source text)'}"
        for n, row, source, semantic, review in broken[:_REPAIR_MAX_ROWS]
    )
    try:
        reply = _json_object(provider.complete(system=load_prompt("repair_system"), user=user))
        fixes = reply.get("fixes") or []
    except Exception:
        return [f"{len(broken)} USMOs break the wording rules; the rewrite call failed."]
    wanted = {n for n, _row, _source, _semantic, _review in broken}
    taken = {" ".join(row["usmo"].lower().split()) for row in rows}
    fixed = 0
    for fix in fixes:
        if not isinstance(fix, Mapping) or not isinstance(fix.get("row"), int):
            continue
        n = fix["row"]
        if n not in wanted or not 1 <= n <= len(rows):
            continue
        usmo = _full_stop(fix.get("usmo"))
        if not usmo:
            continue
        row = rows[n - 1]
        source = standards_text_for_fields(row) or str(row.get("standards") or "")
        semantic, review = usmo_quality_issues(usmo, source)
        if semantic or review:
            continue
        if repair_rejected(row["usmo"], usmo, source):
            continue
        key = " ".join(usmo.lower().split())
        if key in taken:
            continue
        taken.discard(" ".join(row["usmo"].lower().split()))
        taken.add(key)
        row["usmo"] = usmo
        row["usmo_objectives"] = _objectives(fix.get("objectives"), usmo)
        wanted.discard(n)
        fixed += 1
    notes = [f"Rewrote {fixed} USMOs that broke the wording rules."] if fixed else []
    if wanted:
        notes.append(f"{len(wanted)} USMOs still break the wording rules (rows {sorted(wanted)}).")
    return notes
