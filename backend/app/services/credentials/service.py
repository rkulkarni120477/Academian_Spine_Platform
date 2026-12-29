"""Credential proposal lifecycle: propose from URLs, read back, and the issuer approval rule.

Proposals are stored as PROPOSED. This module has no approve or publish path. The rule in
``assert_may_approve`` is the check any future approval must call. An issuer may not approve
a proposal they produced.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.credential_graph import Check, Fetch, run_credential_graph
from app.core.url_guard import fetch_text, validate_public_url
from app.db.models import AuditEvent
from app.db.session import set_tenant_context
from app.services.credentials.models import PROPOSED, CredentialProposal
from app.services.identity import Principal
from app.services.llm.provider import ChatProvider
from app.services.spine import authoring
from app.services.spine.authoring import ForbiddenError, InvalidInputError, NotFoundError

MAX_NAME_CHARS = 255
MAX_TYPED_URLS = 4


def _check_name(name: str) -> str:
    cleaned = " ".join(name.split())
    if not cleaned or len(cleaned) > MAX_NAME_CHARS:
        raise InvalidInputError("credential name is required and must be at most 255 characters")
    return cleaned


def validate_public_url_str(url: str) -> str:
    """Canonical URL when public; raises ``UnsafeUrlError`` (a ValueError) otherwise."""
    return validate_public_url(url).url


def assert_may_approve(proposal: CredentialProposal, approver_id: uuid.UUID) -> None:
    """Refuse approval by the proposal's issuer. Any approval path must call this first."""
    if proposal.proposed_by == approver_id:
        raise ForbiddenError("the issuer of a proposal cannot approve it")


def propose(
    db: Session,
    principal: Principal,
    spine_id: uuid.UUID,
    credential_name: str,
    typed_urls: Sequence[str],
    *,
    provider: ChatProvider | None = None,
    check: Check = validate_public_url_str,
    fetch: Fetch = fetch_text,
) -> CredentialProposal:
    set_tenant_context(db, principal.tenant.id)
    spine = authoring.get_spine(db, principal, spine_id)
    authoring.require_writer(principal, spine)
    name = _check_name(credential_name)
    if len(typed_urls) > MAX_TYPED_URLS:
        raise InvalidInputError(f"at most {MAX_TYPED_URLS} URLs per request")

    state = run_credential_graph(
        name, list(typed_urls), provider=provider, check=check, fetch=fetch
    )
    urls = state.get("urls", [])
    proposal = CredentialProposal(
        id=uuid.uuid4(),
        tenant_id=principal.tenant.id,
        spine_id=spine.id,
        credential_name=name,
        source_url=urls[0] if urls else "",
        proposed_by=principal.user.id,
        status=PROPOSED,
        items_json=json.dumps(state.get("items", []), sort_keys=True),
        problems="\n".join(state.get("problems", [])),
    )
    db.add(proposal)
    db.add(
        AuditEvent(
            id=uuid.uuid4(),
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            action="credential_proposed",
            entity_type="credential_proposal",
            entity_id=proposal.id,
            detail=f"items={len(state.get('items', []))}",
        )
    )
    db.commit()
    return proposal


def get_proposal(db: Session, principal: Principal, proposal_id: uuid.UUID) -> CredentialProposal:
    set_tenant_context(db, principal.tenant.id)
    proposal = db.scalar(select(CredentialProposal).where(CredentialProposal.id == proposal_id))
    if proposal is None:
        raise NotFoundError("not found")
    # Reading follows the Spine's own visibility rules.
    authoring.get_spine(db, principal, proposal.spine_id)
    return proposal
