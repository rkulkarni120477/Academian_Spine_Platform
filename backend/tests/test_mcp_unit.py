"""MCP unit tests. No database: token format, scope gating, contract checks, and the stdio protocol."""

from __future__ import annotations

import io
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.mcp import server as mcp_server
from app.mcp.tools import TOOLS_BY_NAME, tools_for
from app.services.mcp import proposals
from app.services.mcp.errors import McpAuthError, McpInvalid
from app.services.mcp.models import McpClient
from app.services.mcp.tokens import TOKEN_PREFIX, authenticate_client, hash_token


def _client(scope: str = "read") -> McpClient:
    return McpClient(
        id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        name="agent",
        scope=scope,
        token_hash=hash_token("unused"),
        created_by=uuid.uuid4(),
        created_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        revoked_at=None,
        last_used_at=None,
    )


def test_token_hash_is_stable_and_hides_the_token() -> None:
    token = f"{TOKEN_PREFIX}{uuid.uuid4().hex}.secret-value-123"
    digest = hash_token(token)
    assert digest == hash_token(token)
    assert len(digest) == 64
    assert "secret-value-123" not in digest
    assert token not in digest


@pytest.mark.parametrize(
    "token",
    ["", "bearer-without-prefix", "mcp_notauuid.secret", f"{TOKEN_PREFIX}{uuid.uuid4().hex}"],
)
def test_malformed_tokens_are_rejected_before_any_lookup(token: str) -> None:
    class ExplodingSession:
        def get(self, *_args: Any) -> None:
            raise AssertionError("malformed tokens must not reach the database")

    with pytest.raises(McpAuthError):
        authenticate_client(ExplodingSession(), token)  # type: ignore[arg-type]


def test_read_credential_sees_only_read_tools() -> None:
    names = {tool.name for tool in tools_for(_client("read"))}
    assert names == {"list_spines", "get_rows", "get_proposal_status"}


def test_write_credential_sees_write_tools_but_no_direct_mutation() -> None:
    names = {tool.name for tool in tools_for(_client("write"))}
    assert {"propose_row_add", "propose_row_update", "propose_row_delete"} <= names
    # No tool name that writes or deletes directly, or approves or publishes.
    for forbidden in ("approve", "publish", "update_row", "delete_row", "add_row"):
        assert not any(forbidden in name for name in names if not name.startswith("propose_"))


def test_no_tool_mints_identifiers_or_standards() -> None:
    for tool in TOOLS_BY_NAME.values():
        props = tool.input_schema.get("properties", {})
        assert not any(
            key in props for key in ("usmo_id", "standard_id", "catalog_id", "uri", "external_id")
        )


def test_headers_are_checked_against_the_contract() -> None:
    with pytest.raises(McpInvalid):
        proposals._normalize_headers({"Not_A_Column": "x"})
    with pytest.raises(McpInvalid):
        proposals._normalize_headers({"Blooms_Level": "NOT_A_LEVEL_XYZ" * 50})
    clean = proposals._normalize_headers({"Course_ID_National": "  C-1  "})
    assert clean == {"Course_ID_National": "C-1"}


def test_proposal_hash_binds_payload_and_target() -> None:
    spine, version, row = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    base: dict[str, Any] = {"before": {"A": "1"}, "after": {"A": "2"}, "changes": {"A": "2"}}
    first = proposals.compute_hash(
        action="UPDATE_ROW",
        spine_id=spine,
        version_id=version,
        row_id=row,
        expected_revision=1,
        payload=base,
    )
    changed = dict(base, after={"A": "3"})
    second = proposals.compute_hash(
        action="UPDATE_ROW",
        spine_id=spine,
        version_id=version,
        row_id=row,
        expected_revision=1,
        payload=changed,
    )
    assert first != second
    assert first == proposals.compute_hash(
        action="UPDATE_ROW",
        spine_id=spine,
        version_id=version,
        row_id=row,
        expected_revision=1,
        payload=base,
    )


class _FakeSession:
    def __enter__(self) -> _FakeSession:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None


def _rpc(server: mcp_server.StdioMcpServer, method: str, params: Any = None) -> dict[str, Any]:
    response = server.handle({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    assert response is not None
    return response


@pytest.fixture
def stub_auth(monkeypatch: pytest.MonkeyPatch) -> dict[str, McpClient]:
    """Replace database authentication and auditing so the protocol can run without a DB."""
    state: dict[str, McpClient] = {"client": _client("read")}

    def fake_auth(_db: object, token: str) -> McpClient:
        if token != "good":
            raise McpAuthError("invalid credentials")
        return state["client"]

    monkeypatch.setattr(mcp_server, "authenticate_client", fake_auth)
    monkeypatch.setattr(mcp_server, "audit_client_call", lambda *_a, **_k: None)
    return state


def test_protocol_lists_only_permitted_tools(stub_auth: dict[str, McpClient]) -> None:
    server = mcp_server.StdioMcpServer("good", lambda: _FakeSession())  # type: ignore[arg-type,return-value]
    listed = {t["name"] for t in _rpc(server, "tools/list")["result"]["tools"]}
    assert "propose_row_add" not in listed
    stub_auth["client"] = _client("write")
    listed = {t["name"] for t in _rpc(server, "tools/list")["result"]["tools"]}
    assert "propose_row_add" in listed


def test_read_credential_cannot_call_a_write_tool(stub_auth: dict[str, McpClient]) -> None:
    server = mcp_server.StdioMcpServer("good", lambda: _FakeSession())  # type: ignore[arg-type,return-value]
    response = _rpc(
        server,
        "tools/call",
        {"name": "propose_row_add", "arguments": {"spine_id": "x", "version_id": "y", "row": {}}},
    )
    assert response["result"]["isError"] is True
    assert "not available" in response["result"]["content"][0]["text"]


def test_bad_token_gets_generic_error_and_no_tool_data(stub_auth: dict[str, McpClient]) -> None:
    server = mcp_server.StdioMcpServer("bad-token", lambda: _FakeSession())  # type: ignore[arg-type,return-value]
    response = _rpc(server, "tools/call", {"name": "list_spines", "arguments": {}})
    assert response["result"]["isError"] is True
    assert "not authenticated" in response["result"]["content"][0]["text"]
    assert "bad-token" not in json.dumps(response)


def test_serve_handles_parse_errors_and_notifications(stub_auth: dict[str, McpClient]) -> None:
    server = mcp_server.StdioMcpServer("good", lambda: _FakeSession())  # type: ignore[arg-type,return-value]
    stdin = io.StringIO(
        "not json\n"
        '{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
        '{"jsonrpc":"2.0","id":7,"method":"ping"}\n'
    )
    stdout = io.StringIO()
    mcp_server.serve(server, stdin, stdout)
    lines = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert lines[0]["error"]["code"] == -32700
    assert lines[1] == {"jsonrpc": "2.0", "id": 7, "result": {}}
    assert len(lines) == 2


def test_unknown_method_is_rejected(stub_auth: dict[str, McpClient]) -> None:
    server = mcp_server.StdioMcpServer("good", lambda: _FakeSession())  # type: ignore[arg-type,return-value]
    assert _rpc(server, "resources/list")["error"]["code"] == -32601
