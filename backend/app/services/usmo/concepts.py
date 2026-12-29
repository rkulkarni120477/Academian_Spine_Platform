"""Concepts and alignments: proposals by writers, decisions by human reviewers only.

A concept ties one persisted spine row to one USMO registry entry. An alignment ties a
concept to one catalog item. Both start PROPOSED. Only a human SME_REVIEWER or ADMIN can
approve or reject, and only from PROPOSED; an APPROVED or REJECTED record is never
silently changed. No identifier or URI is minted here: every reference comes from an
existing tenant row.
"""

from __future__ import annotations

import re
import uuid
from typing import Final, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import MembershipRole, SpineRow
from app.services.identity import Principal
from app.services.usmo.models import Alignment, CatalogItem, Concept, UsmoEntry

WRITER_ROLES: Final = frozenset({MembershipRole.CREATOR, MembershipRole.ADMIN})
REVIEWER_ROLES: Final = frozenset({MembershipRole.SME_REVIEWER, MembershipRole.ADMIN})
Decision = Literal["APPROVE", "REJECT"]
_ALIGNMENT_TYPE = re.compile(r"^[A-Z][A-Z_]{0,39}$")
_LABEL_MAX = 500


class AuthorityError(ValueError):
    """Business-rule failure. The message is safe to return to the client."""


class AuthorityNotFound(AuthorityError):
    pass


class AuthorityForbidden(AuthorityError):
    pass


def _require(principal: Principal, allowed: frozenset[MembershipRole]) -> None:
    if principal.membership.role not in allowed:
        raise AuthorityForbidden("forbidden")


def _decide(current: str, decision: Decision) -> str:
    if current != "PROPOSED":
        raise AuthorityError(f"only a PROPOSED record can be decided (this one is {current})")
    return "APPROVED" if decision == "APPROVE" else "REJECTED"


def propose_concept(
    session: Session,
    principal: Principal,
    spine_row_id: uuid.UUID,
    usmo_entry_id: uuid.UUID,
    label: str,
) -> Concept:
    _require(principal, WRITER_ROLES)
    text = label.strip()
    if not text or len(text) > _LABEL_MAX:
        raise AuthorityError(f"label is required and must be at most {_LABEL_MAX} characters")
    tenant_id = principal.tenant.id
    if (
        session.scalar(
            select(SpineRow.id).where(SpineRow.id == spine_row_id, SpineRow.tenant_id == tenant_id)
        )
        is None
    ):
        raise AuthorityNotFound("spine row not found")
    if (
        session.scalar(
            select(UsmoEntry.id).where(
                UsmoEntry.id == usmo_entry_id, UsmoEntry.tenant_id == tenant_id
            )
        )
        is None
    ):
        raise AuthorityNotFound("USMO entry not found")
    concept = Concept(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        spine_row_id=spine_row_id,
        usmo_entry_id=usmo_entry_id,
        label=text,
        origin="MANUAL",
        status="PROPOSED",
    )
    session.add(concept)
    session.flush()
    return concept


def review_concept(
    session: Session, principal: Principal, concept_id: uuid.UUID, decision: Decision
) -> Concept:
    _require(principal, REVIEWER_ROLES)
    concept = session.scalar(
        select(Concept).where(Concept.id == concept_id, Concept.tenant_id == principal.tenant.id)
    )
    if concept is None:
        raise AuthorityNotFound("concept not found")
    concept.status = _decide(concept.status, decision)
    session.flush()
    return concept


def propose_alignment(
    session: Session,
    principal: Principal,
    concept_id: uuid.UUID,
    catalog_item_id: uuid.UUID,
    alignment_type: str,
    rationale: str,
) -> Alignment:
    _require(principal, WRITER_ROLES)
    if not _ALIGNMENT_TYPE.fullmatch(alignment_type):
        raise AuthorityError("alignment_type must be upper-case letters or underscore")
    tenant_id = principal.tenant.id
    if (
        session.scalar(
            select(Concept.id).where(Concept.id == concept_id, Concept.tenant_id == tenant_id)
        )
        is None
    ):
        raise AuthorityNotFound("concept not found")
    if (
        session.scalar(
            select(CatalogItem.id).where(
                CatalogItem.id == catalog_item_id, CatalogItem.tenant_id == tenant_id
            )
        )
        is None
    ):
        raise AuthorityNotFound("catalog item not found")
    alignment = Alignment(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        concept_id=concept_id,
        catalog_item_id=catalog_item_id,
        alignment_type=alignment_type,
        origin="MANUAL",
        status="PROPOSED",
        rationale=rationale.strip()[:2000],
    )
    session.add(alignment)
    session.flush()
    return alignment


def review_alignment(
    session: Session, principal: Principal, alignment_id: uuid.UUID, decision: Decision
) -> Alignment:
    _require(principal, REVIEWER_ROLES)
    alignment = session.scalar(
        select(Alignment).where(
            Alignment.id == alignment_id, Alignment.tenant_id == principal.tenant.id
        )
    )
    if alignment is None:
        raise AuthorityNotFound("alignment not found")
    alignment.status = _decide(alignment.status, decision)
    session.flush()
    return alignment
