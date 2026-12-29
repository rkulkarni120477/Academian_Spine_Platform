"""Approval and client-admin routes: deny by default, and MCP credentials never reach them.

These tests need no database. Each request is rejected before any query runs.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import approvals, mcp_clients

ID = "00000000-0000-0000-0000-000000000000"
ROUTES = [
    ("GET", "/api/v1/approvals"),
    ("POST", f"/api/v1/approvals/{ID}/approve"),
    ("POST", f"/api/v1/approvals/{ID}/reject"),
    ("GET", "/api/v1/mcp/clients"),
    ("POST", "/api/v1/mcp/clients"),
    ("POST", f"/api/v1/mcp/clients/{ID}/revoke"),
]
BODY = {"proposal_hash": "a" * 64, "note": "", "name": "agent", "scope": "write"}
MCP_HEADER = {"Authorization": "Bearer mcp_00000000000000000000000000000000.secret"}


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    app.include_router(approvals.router)
    app.include_router(mcp_clients.router)
    return TestClient(app)


def _send(client: TestClient, method: str, path: str, headers: dict[str, str]) -> int:
    body = None if method == "GET" or path.endswith("revoke") else BODY
    response = client.request(method, path, json=body, headers=headers)
    return response.status_code


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_unauthenticated_requests_are_denied(client: TestClient, method: str, path: str) -> None:
    assert _send(client, method, path, {}) == 401


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_mcp_credentials_are_denied_on_every_route(
    client: TestClient, method: str, path: str
) -> None:
    assert _send(client, method, path, MCP_HEADER) == 403
