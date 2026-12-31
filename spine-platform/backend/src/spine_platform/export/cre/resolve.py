"""Logical-value resolution for the CRE workbook (no database access).

One CRE row per exportable concept. Authority per exported field (ported from the
reference readiness rules):

- K12 Cluster / Pathway: the persisted spine row's national cluster and pathway.
- K12 Subject: the USMO entry's operator-supplied subject code, shown as the active
  taxonomy name. A missing or inactive subject blocks.
- USMO ID / text: the USMO entry's ``usmo_id`` and title.
- Catalog id / text / uri: APPROVED alignments only, pinned to ACTIVE catalog versions.
  REJECTED alignments are skipped and PROPOSED ones are excluded with a warning.

Nothing is inferred, defaulted, or minted. Any blocking condition stops the export.
The builder writes exactly the values this module returns.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from spine_platform.export.cre.profile import UNRESOLVED_ROLE, ExportProfile

CELL_LIMIT = 32_767

# Blocking codes.
BLOCK_NO_VALUES = "CRE_NO_AUTHORITY_VALUES"
BLOCK_CONCEPT_NOT_APPROVED = "CONCEPT_NOT_APPROVED"
BLOCK_CONCEPT_NOT_RESOLVED = "CONCEPT_NOT_RESOLVED"
BLOCK_SUBJECT_MISSING = "K12_SUBJECT_MISSING"
BLOCK_SUBJECT_INVALID = "K12_SUBJECT_INVALID"
BLOCK_DUPLICATE_USMO = "DUPLICATE_USMO_ID"
BLOCK_CATALOG_NOT_ACTIVE = "CATALOG_VERSION_NOT_ACTIVE"
BLOCK_CELL_TOO_LONG = "CELL_TOO_LONG"
# Warning codes.
WARN_ALIGNMENT_NOT_APPROVED = "ALIGNMENT_NOT_APPROVED"
WARN_CATALOG_KEY_NOT_IN_PROFILE = "CATALOG_KEY_NOT_IN_PROFILE"
WARN_DESTINATION_UNBOUND = "DESTINATION_UNBOUND"
WARN_FIELD_UNRESOLVED = "CRE_FIELD_UNRESOLVED"

ACTIVE_CATALOG_VERSION = "ACTIVE"


@dataclass(frozen=True)
class AuthorityEntry:
    usmo_id: str
    title: str
    k12_subject_code: str | None


@dataclass(frozen=True)
class AlignmentInput:
    status: str  # PROPOSED, APPROVED or REJECTED
    catalog_key: str
    catalog_version_status: str  # DRAFT, ACTIVE or RETIRED
    external_id: str
    title: str
    uri: str | None


@dataclass(frozen=True)
class ConceptInput:
    concept_id: uuid.UUID
    status: str  # PROPOSED, APPROVED or REJECTED
    spine_row: Mapping[str, str]
    usmo: AuthorityEntry | None
    alignments: Sequence[AlignmentInput] = ()


@dataclass(frozen=True)
class ReferenceData:
    """Tenant reference lookups the resolver needs. Read by the caller, never here."""

    subject_names: Mapping[str, str]  # active K12 subject code -> name
    active_catalog_keys: frozenset[str]


@dataclass
class ResolvedRow:
    """One CRE row: a concept and its logical values keyed ``<group_key>.<field>``."""

    source_id: uuid.UUID
    values: dict[str, str]


@dataclass
class Resolution:
    rows: list[ResolvedRow]
    warnings: list[dict[str, Any]] = field(default_factory=list)
    blocking: list[dict[str, Any]] = field(default_factory=list)


def _cond(code: str, message: str, details: dict[str, Any]) -> dict[str, Any]:
    return {"code": code, "message": message, "details": details}


def _cell(value: str | None) -> str:
    return (value or "").replace("\r\n", "\n").replace("\r", "\n")


def _catalog_values(profile: ExportProfile, items: Iterable[AlignmentInput]) -> dict[str, str]:
    """Group the approved alignment items by destination group, one line per distinct item."""
    by_group: dict[str, dict[str, AlignmentInput]] = defaultdict(dict)
    for item in items:
        group = profile.group_for_catalog_key(item.catalog_key)
        if group is None:
            continue
        by_group[group.group_key].setdefault(item.external_id, item)
    values: dict[str, str] = {}
    for group_key, distinct in by_group.items():
        group = profile.group(group_key)
        if group is None:
            continue
        ordered = [distinct[k] for k in sorted(distinct)]
        for mapping in group.fields:
            if mapping.field_role == UNRESOLVED_ROLE:
                continue  # never written (ADR-CRE-011)
            attr = {"id": "external_id", "text": "title", "uri": "uri"}[mapping.name]
            values[f"{group_key}.{mapping.name}"] = "\n".join(
                _cell(getattr(i, attr)) for i in ordered
            )
    return values


def resolve_rows(
    profile: ExportProfile, concepts: Sequence[ConceptInput], reference: ReferenceData
) -> Resolution:
    """Resolve every concept in order. Pure: reads nothing but its arguments."""
    if not isinstance(reference, ReferenceData):
        raise TypeError("reference must be ReferenceData")
    result = Resolution(rows=[])
    blocking, warnings = result.blocking, result.warnings
    usmo_seen: dict[str, list[str]] = defaultdict(list)

    for concept in concepts:
        if concept.status == "REJECTED":
            continue
        ref = {"concept_id": str(concept.concept_id)}
        ok = True
        if concept.status != "APPROVED":
            blocking.append(
                _cond(
                    BLOCK_CONCEPT_NOT_APPROVED,
                    "every exported concept must be APPROVED",
                    {**ref, "status": concept.status},
                )
            )
            ok = False
        if concept.usmo is None:
            blocking.append(
                _cond(
                    BLOCK_CONCEPT_NOT_RESOLVED,
                    "every exported concept must be linked to a USMO entry",
                    ref,
                )
            )
            continue
        usmo_seen[concept.usmo.usmo_id].append(str(concept.concept_id))
        ref = {**ref, "usmo_id": concept.usmo.usmo_id}
        code = concept.usmo.k12_subject_code
        subject_name = None
        if code is None:
            blocking.append(
                _cond(
                    BLOCK_SUBJECT_MISSING, f"USMO {concept.usmo.usmo_id} has no K-12 subject", ref
                )
            )
            ok = False
        elif code not in reference.subject_names:
            blocking.append(
                _cond(
                    BLOCK_SUBJECT_INVALID,
                    f"USMO {concept.usmo.usmo_id} subject is not an active K-12 subject",
                    {**ref, "k12_subject_code": code},
                )
            )
            ok = False
        else:
            subject_name = reference.subject_names[code]

        alignment_values: dict[str, str] = {}
        approved_items: list[AlignmentInput] = []
        for item in concept.alignments:
            aref = {**ref, "external_id": item.external_id, "catalog_key": item.catalog_key}
            if item.status == "REJECTED":
                continue
            if item.status != "APPROVED":
                warnings.append(
                    _cond(
                        WARN_ALIGNMENT_NOT_APPROVED,
                        "a PROPOSED alignment is excluded from the export",
                        aref,
                    )
                )
                continue
            if item.catalog_version_status != ACTIVE_CATALOG_VERSION:
                blocking.append(
                    _cond(
                        BLOCK_CATALOG_NOT_ACTIVE,
                        f"{item.external_id} is pinned to a non-ACTIVE catalog version",
                        {**aref, "version_status": item.catalog_version_status},
                    )
                )
                ok = False
                continue
            if profile.group_for_catalog_key(item.catalog_key) is None:
                warnings.append(
                    _cond(
                        WARN_CATALOG_KEY_NOT_IN_PROFILE,
                        f"profile has no destination {item.catalog_key}",
                        aref,
                    )
                )
                continue
            approved_items.append(item)
        if ok:
            alignment_values = _catalog_values(profile, approved_items)

        if not ok or subject_name is None or concept.usmo is None:
            continue
        values = {
            "CORE_K12.k12_cluster": _cell(concept.spine_row.get("national_cluster")),
            "CORE_K12.k12_pathway": _cell(concept.spine_row.get("national_pathway")),
            "CORE_K12.k12_subject": _cell(subject_name),
            "USMO.usmo_id": _cell(concept.usmo.usmo_id),
            "USMO.usmo_text": _cell(concept.usmo.title),
            **alignment_values,
        }
        for key, value in sorted(values.items()):
            if len(value) > CELL_LIMIT:
                blocking.append(
                    _cond(
                        BLOCK_CELL_TOO_LONG,
                        f"{key} exceeds {CELL_LIMIT} characters",
                        {**ref, "field": key},
                    )
                )
        result.rows.append(ResolvedRow(source_id=concept.concept_id, values=values))

    for usmo_id, ids in sorted(usmo_seen.items()):
        if len(ids) > 1:
            blocking.append(
                _cond(
                    BLOCK_DUPLICATE_USMO,
                    f"USMO {usmo_id} is used by more than one concept",
                    {"usmo_id": usmo_id, "concept_ids": sorted(ids)},
                )
            )

    if not result.rows:
        blocking.append(
            _cond(
                BLOCK_NO_VALUES, "no approved CRE authority data is available for this version", {}
            )
        )

    for group in profile.groups:
        if group.catalog_key is not None and group.catalog_key not in reference.active_catalog_keys:
            warnings.append(
                _cond(
                    WARN_DESTINATION_UNBOUND,
                    f"no ACTIVE catalog version is bound to {group.catalog_key}",
                    {"group_key": group.group_key, "catalog_key": group.catalog_key},
                )
            )
        for mapping in group.fields:
            if mapping.field_role == UNRESOLVED_ROLE:
                warnings.append(
                    _cond(
                        WARN_FIELD_UNRESOLVED,
                        f"{mapping.key} is unresolved and is never written",
                        {"field": mapping.key, "decision_ref": mapping.decision_ref},
                    )
                )
    warnings.sort(key=lambda w: (w["code"], w["message"]))
    blocking.sort(key=lambda b: (b["code"], b["message"]))
    return result
