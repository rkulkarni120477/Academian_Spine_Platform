"""K-12 route unit tests. No database, no model call: dependencies and the service are stubbed."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI, status
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.api import deps
from app.api.routes import k12
from app.db.models import MembershipRole
from app.services.k12.service import K12ServiceError
from app.services.llm.provider import ProviderError
from app.services.spine import authoring
from app.services.spine.authoring import ForbiddenError

SPINE_PATH = "/api/v1/spines/{}/k12-generation"


def _dependency_calls(route: APIRoute) -> set[Any]:
    found: set[Any] = set()
    stack = list(route.dependant.dependencies)
    while stack:
        dep = stack.pop()
        found.add(dep.call)
        stack.extend(dep.dependencies)
    return found


def test_k12_route_requires_an_authenticated_principal() -> None:
    routes = [r for r in k12.router.routes if isinstance(r, APIRoute)]
    assert [r.path for r in routes] == ["/api/v1/spines/{spine_id}/k12-generation"]
    for route in routes:
        assert deps.authenticated_principal in _dependency_calls(route)


def test_request_body_rejects_model_or_client_supplied_ids() -> None:
    with pytest.raises(ValueError):
        k12.K12GenerationRequest.model_validate({"cluster": "x", "usmo_id": "USMO-1"})
    with pytest.raises(ValueError):
        k12.K12GenerationRequest.model_validate({"rows": [{"course_id_national": "A"}]})


def _principal(role: MembershipRole) -> Any:
    user = SimpleNamespace(id=uuid.uuid4())
    tenant = SimpleNamespace(id=uuid.uuid4())
    membership = SimpleNamespace(role=role)
    return SimpleNamespace(user=user, tenant=tenant, membership=membership)


def _spine() -> Any:
    return SimpleNamespace(id=uuid.uuid4())


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(k12.router)
    app.dependency_overrides[deps.get_settings_dep] = lambda: SimpleNamespace()
    app.dependency_overrides[deps.db_session] = lambda: iter([SimpleNamespace()])
    app.dependency_overrides[deps.authenticated_principal] = lambda: _principal(
        MembershipRole.ADMIN
    )
    monkeypatch.setattr(authoring, "get_spine", lambda db, p, sid: _spine())
    monkeypatch.setattr(k12, "build_provider", lambda settings, purpose: object())
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _version() -> Any:
    return SimpleNamespace(
        id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        version_number=3,
        status=SimpleNamespace(value="DRAFT"),
    )


def test_success_returns_draft_version_and_warnings(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}

    def fake(db: Any, principal: Any, spine: Any, provider: Any, *, inputs: Any) -> Any:
        seen["purpose_provider"] = provider
        seen["cluster"] = inputs.cluster
        return SimpleNamespace(version=_version(), row_count=2, warnings=["w1"])

    monkeypatch.setattr(k12, "generate_k12_draft", fake)
    response = client.post(SPINE_PATH.format(uuid.uuid4()), json={"cluster": "Health"})
    assert response.status_code == status.HTTP_201_CREATED
    body = response.json()
    assert body == {
        "version_id": "11111111-1111-1111-1111-111111111111",
        "version_number": 3,
        "status": "DRAFT",
        "row_count": 2,
        "warnings": ["w1"],
    }
    assert seen["cluster"] == "Health"


@pytest.mark.parametrize(
    ("code", "expected"),
    [("no_valid_rows", 422), ("contract_violation", 422), ("something_else", 422)],
)
def test_service_codes_map_to_fixed_4xx(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, code: str, expected: int
) -> None:
    def fake(*args: Any, **kwargs: Any) -> Any:
        raise K12ServiceError(code)

    monkeypatch.setattr(k12, "generate_k12_draft", fake)
    response = client.post(SPINE_PATH.format(uuid.uuid4()), json={})
    assert response.status_code == expected
    assert response.json()["detail"] in {
        "no valid K-12 rows were produced",
        "generated rows failed the national contract",
        "K-12 generation failed",
    }


def test_provider_failure_is_503_without_provider_text(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake(*args: Any, **kwargs: Any) -> Any:
        raise ProviderError("secret upstream detail")

    monkeypatch.setattr(k12, "generate_k12_draft", fake)
    response = client.post(SPINE_PATH.format(uuid.uuid4()), json={})
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert "secret upstream detail" not in response.text


def test_viewer_is_denied_before_any_model_call(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def deny(db: Any, principal: Any, spine: Any, provider: Any, **kwargs: Any) -> Any:
        raise ForbiddenError("forbidden")

    calls: list[str] = []
    monkeypatch.setattr(k12, "generate_k12_draft", deny)
    monkeypatch.setattr(k12, "build_provider", lambda s, p: calls.append(p) or object())
    client.app.dependency_overrides[deps.authenticated_principal] = lambda: _principal(
        MembershipRole.VIEWER
    )
    response = client.post(SPINE_PATH.format(uuid.uuid4()), json={})
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert calls == ["generation"]
