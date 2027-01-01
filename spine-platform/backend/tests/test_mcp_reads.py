"""MCP mount at /mcp: bearer auth, tenant isolation, role visibility and the four read tools.

Real PostgreSQL on a disposable cluster. Each call goes through the same bearer and tenant path as
REST. The app runs inside `with TestClient(...)` so its lifespan starts the MCP session manager.
"""

import json
import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    DRAFT_SPINE,
    DRAFT_VERSION,
    OTHER_CREATOR,
    OTHER_SPINE,
    PUBLISHED_SPINE,
    TENANT_A,
    TENANT_B,
    VIEWER,
    api,
    headers,
)

from spine_platform.main import create_app

MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
MISSING_ROW = uuid.UUID("79000000-0000-4000-8000-000000000999")


@pytest.fixture
def current_versions(api):  # noqa: F811
    """Point the draft and published spines at their versions, as the service does on publish."""
    with api.begin() as c:
        c.execute(
            sa.text("UPDATE spines SET current_version_id = :v WHERE id = :s"),
            {"v": DRAFT_VERSION, "s": DRAFT_SPINE},
        )
        c.execute(
            sa.text("UPDATE spines SET current_version_id = :v WHERE id = :s"),
            {
                "v": uuid.UUID("71000000-0000-4000-8000-000000000002"),
                "s": PUBLISHED_SPINE,
            },
        )
    return api


def _call(client, user, tenant, tool, arguments, spine_headers=None):
    """Initialise, then call one tool. Returns the tool's own dict (or the HTTP error body)."""
    auth = headers(user, tenant)
    init = client.post(
        "/mcp/",
        headers={**MCP_HEADERS, **auth, **(spine_headers or {})},
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "0"},
            },
        },
    )
    if init.status_code != 200:
        return {"http_status": init.status_code, "body": init.json()}
    response = client.post(
        "/mcp/",
        headers={**MCP_HEADERS, **auth, **(spine_headers or {})},
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    if result.get("structuredContent") is not None:
        return result["structuredContent"]
    return json.loads(result["content"][0]["text"])


def test_mcp_refuses_requests_without_a_bearer_token(api):  # noqa: F811
    with TestClient(create_app()) as client:
        response = client.post(
            "/mcp/", headers=MCP_HEADERS, json={"jsonrpc": "2.0", "id": 1, "method": "initialize"}
        )
    assert response.status_code == 401
    assert response.json()["error"] == "AUTH_REQUIRED"


def test_mcp_refuses_an_invalid_token(api):  # noqa: F811
    with TestClient(create_app()) as client:
        response = client.post(
            "/mcp/",
            headers={**MCP_HEADERS, "Authorization": "Bearer not-a-token"},
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
        )
    assert response.status_code == 401
    assert response.json()["error"] == "INVALID_TOKEN"


def test_creator_reads_a_spine_and_its_subjects(current_versions):
    with TestClient(create_app()) as client:
        spine = _call(client, CREATOR, TENANT_A, "get_spine", {"spine_id": str(DRAFT_SPINE)})
        subjects = _call(client, CREATOR, TENANT_A, "list_subjects", {"spine_id": str(DRAFT_SPINE)})
    assert spine["name"] == "Draft spine"
    assert spine["current_version_id"] == str(DRAFT_VERSION)
    assert spine["row_count"] == 1
    assert subjects["subjects"] == [{"subject": "v-competency_domain", "row_count": 1}]


def test_find_and_get_rows_return_the_row_and_its_revision(current_versions):
    with TestClient(create_app()) as client:
        by_query = _call(
            client, CREATOR, TENANT_A, "find_rows", {"spine_id": str(DRAFT_SPINE), "query": "skill"}
        )
        assert len(by_query["rows"]) == 1  # the fixture statement is "v-national_skill_statement"
        found = _call(
            client,
            CREATOR,
            TENANT_A,
            "find_rows",
            {"spine_id": str(DRAFT_SPINE), "row_orders": [1]},
        )
        assert len(found["rows"]) == 1
        row_id = found["rows"][0]["id"]
        loaded = _call(
            client,
            CREATOR,
            TENANT_A,
            "get_rows",
            {"spine_id": str(DRAFT_SPINE), "row_ids": [row_id]},
        )
    assert loaded["version_id"] == str(DRAFT_VERSION)
    assert loaded["rows"][0]["id"] == row_id
    assert loaded["rows"][0]["course_id_national"] == "v-course_id_national"


def test_get_rows_refuses_an_id_that_is_not_on_the_current_version(current_versions):
    with TestClient(create_app()) as client:
        result = _call(
            client,
            CREATOR,
            TENANT_A,
            "get_rows",
            {"spine_id": str(DRAFT_SPINE), "row_ids": [str(MISSING_ROW)]},
        )
    assert result["error"] == "NOT_FOUND"


def test_other_tenant_cannot_read_a_spine_through_mcp(current_versions):
    with TestClient(create_app()) as client:
        # OTHER_CREATOR is a member of tenant B only; asking for tenant A's spine must fail.
        result = _call(client, OTHER_CREATOR, TENANT_B, "get_spine", {"spine_id": str(DRAFT_SPINE)})
        own = _call(client, OTHER_CREATOR, TENANT_B, "get_spine", {"spine_id": str(OTHER_SPINE)})
    assert result["error"] == "NOT_FOUND"
    # The user's own tenant still reads its spine; it has no current version, so no rows.
    assert own["name"] == "Other tenant spine"
    assert own["current_version_id"] is None
    assert own["row_count"] == 0


def test_tenant_header_for_a_tenant_the_user_is_not_in_is_refused(current_versions):
    with TestClient(create_app()) as client:
        result = _call(client, CREATOR, TENANT_B, "get_spine", {"spine_id": str(DRAFT_SPINE)})
    assert result["http_status"] == 403
    assert result["body"]["error"] == "TENANT_DENIED"


def test_viewer_sees_only_published_spines_through_mcp(current_versions):
    with TestClient(create_app()) as client:
        draft = _call(client, VIEWER, TENANT_A, "get_spine", {"spine_id": str(DRAFT_SPINE)})
        published = _call(client, VIEWER, TENANT_A, "get_spine", {"spine_id": str(PUBLISHED_SPINE)})
    assert draft["error"] == "NOT_FOUND"
    assert published["name"] == "Published spine"


def test_invalid_uuid_is_a_validation_error_not_a_crash(current_versions):
    with TestClient(create_app()) as client:
        result = _call(client, CREATOR, TENANT_A, "get_spine", {"spine_id": "not-a-uuid"})
    assert result["error"] == "VALIDATION_FAILED"
