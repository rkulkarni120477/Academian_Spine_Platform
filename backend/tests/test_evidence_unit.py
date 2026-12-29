"""Unit tests for the verbatim-excerpt rule and the role gates. No database."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from app.db.models import MembershipRole
from app.services.crawl import service as crawl_service
from app.services.evidence import service as evidence_service
from app.services.evidence.service import excerpt_in_text, normalize_space
from app.services.identity import Principal
from app.services.spine.authoring import ForbiddenError


def _principal(role: MembershipRole) -> Principal:
    return cast(
        Principal,
        SimpleNamespace(
            membership=SimpleNamespace(role=role),
            user=SimpleNamespace(id=uuid.uuid4()),
            tenant=SimpleNamespace(id=uuid.uuid4()),
        ),
    )


def test_excerpt_matches_across_whitespace_differences() -> None:
    text = "Students learn\n  network   security\tbasics."
    assert excerpt_in_text("Students learn network security basics.", text)
    assert not excerpt_in_text("students learn network security basics.", text)  # verbatim case


def test_excerpt_that_is_not_in_the_source_is_refused() -> None:
    assert not excerpt_in_text("invented sentence", "Students learn network security.")


def test_blank_excerpt_never_matches() -> None:
    assert not excerpt_in_text("   ", "anything")
    assert normalize_space("  a \n b ") == "a b"


@pytest.mark.parametrize("role", [MembershipRole.VIEWER, MembershipRole.SME_REVIEWER])
def test_crawl_writes_are_creator_or_admin_only(role: MembershipRole) -> None:
    with pytest.raises(ForbiddenError):
        crawl_service.run_crawl(cast(Any, None), _principal(role), uuid.uuid4())


@pytest.mark.parametrize("role", [MembershipRole.VIEWER])
def test_evidence_listing_refused_to_viewers(role: MembershipRole) -> None:
    with pytest.raises(ForbiddenError):
        evidence_service.list_evidence(cast(Any, None), _principal(role), uuid.uuid4())


def test_every_crawl_route_depends_on_authentication() -> None:
    """Deny by default: each route in the crawl router must carry the principal dependency."""
    from app.api.deps import authenticated_principal
    from app.api.routes import crawl

    def depends_on_auth(dependant: Any) -> bool:
        return any(
            dep.call is authenticated_principal or depends_on_auth(dep)
            for dep in dependant.dependencies
        )

    routes = [r for r in crawl.router.routes if hasattr(r, "dependant")]
    assert routes, "crawl router has no routes"
    for route in routes:
        assert depends_on_auth(route.dependant), route.path


def test_crawl_routes_refuse_anonymous_requests() -> None:
    from fastapi import FastAPI

    from app.api.routes import crawl

    app = FastAPI()
    app.include_router(crawl.router)
    client = TestClient(app)
    some_id = uuid.uuid4()
    assert client.get(f"/api/v1/crawls/{some_id}").status_code == 401
    assert client.get(f"/api/v1/spines/{some_id}/evidence").status_code == 401
    assert client.post(f"/api/v1/library/{some_id}/crawls", json={}).status_code == 401
