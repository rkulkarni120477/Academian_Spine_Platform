"""MCP server entrypoint: JSON-RPC 2.0 over stdio, one line per message.

Run from backend/:

    $env:MCP_CLIENT_TOKEN = '<token issued by an ADMIN>'
    .\\.venv\\Scripts\\python.exe -m app.mcp.server

The token is read from the environment, never from an argument, and is never logged.
Each tool call re-authenticates the token, so revocation and expiry take effect at once.
Every tool call writes an audit row with the tenant and client identity.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from typing import Any, TextIO

from sqlalchemy.orm import Session

from app.db.session import get_session_factory
from app.mcp.tools import TOOLS_BY_NAME, tools_for
from app.services.mcp.audit import audit_client_call
from app.services.mcp.errors import McpAuthError, McpServiceError
from app.services.mcp.tokens import authenticate_client

PROTOCOL_VERSION = "2025-06-18"
SERVER_NAME = "academian-spine-platform"
SERVER_VERSION = "0.1.0"
TOKEN_ENV = "MCP_CLIENT_TOKEN"

ERR_PARSE = -32700
ERR_INVALID_REQUEST = -32600
ERR_METHOD_NOT_FOUND = -32601
ERR_INVALID_PARAMS = -32602


class StdioMcpServer:
    def __init__(self, token: str, session_factory: Callable[[], Session]) -> None:
        self._token = token
        self._session_factory = session_factory

    def handle(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """Handle one JSON-RPC message. Returns None for notifications."""
        method = message.get("method")
        request_id = message.get("id")
        is_notification = "id" not in message
        if not isinstance(method, str):
            return _error(request_id, ERR_INVALID_REQUEST, "invalid request")

        if method == "notifications/initialized" or is_notification:
            return None
        if method == "initialize":
            return _result(
                request_id,
                {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                },
            )
        if method == "ping":
            return _result(request_id, {})
        if method == "tools/list":
            return self._tools_list(request_id)
        if method == "tools/call":
            return self._tools_call(request_id, message.get("params"))
        return _error(request_id, ERR_METHOD_NOT_FOUND, "method not found")

    def _tools_list(self, request_id: Any) -> dict[str, Any]:
        try:
            with self._session_factory() as db:
                client = authenticate_client(db, self._token)
                visible = tools_for(client)
        except McpAuthError:
            return _error(request_id, ERR_INVALID_REQUEST, "not authenticated")
        return _result(
            request_id,
            {
                "tools": [
                    {
                        "name": tool.name,
                        "description": tool.description,
                        "inputSchema": tool.input_schema,
                    }
                    for tool in visible
                ]
            },
        )

    def _tools_call(self, request_id: Any, params: Any) -> dict[str, Any]:
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            return _error(request_id, ERR_INVALID_PARAMS, "invalid params")
        name = params["name"]
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return _error(request_id, ERR_INVALID_PARAMS, "arguments must be an object")

        tool = TOOLS_BY_NAME.get(name)
        with self._session_factory() as db:
            try:
                client = authenticate_client(db, self._token)
            except McpAuthError:
                return _tool_result(request_id, {"error": "not authenticated"}, is_error=True)

            if tool is None or tool not in tools_for(client):
                audit_client_call(db, client, tool=name[:64], outcome="denied")
                db.commit()
                return _tool_result(request_id, {"error": "tool not available"}, is_error=True)

            try:
                output = tool.handler(db, client, arguments)
                audit_client_call(db, client, tool=name, outcome="ok")
                db.commit()
                return _tool_result(request_id, output, is_error=False)
            except McpServiceError as exc:
                db.rollback()
                audit_client_call(db, client, tool=name, outcome="rejected")
                db.commit()
                return _tool_result(request_id, {"error": str(exc)}, is_error=True)
            except Exception:
                # Internal details are logged by the server process, never sent to the client.
                db.rollback()
                audit_client_call(db, client, tool=name, outcome="error")
                db.commit()
                return _tool_result(request_id, {"error": "internal error"}, is_error=True)


def _result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _tool_result(request_id: Any, payload: dict[str, Any], *, is_error: bool) -> dict[str, Any]:
    text = json.dumps(payload, default=str)
    return _result(
        request_id,
        {"content": [{"type": "text", "text": text}], "isError": is_error},
    )


def serve(server: StdioMcpServer, stdin: TextIO, stdout: TextIO) -> None:
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            response: dict[str, Any] | None = _error(None, ERR_PARSE, "parse error")
        else:
            if not isinstance(message, dict):
                response = _error(None, ERR_INVALID_REQUEST, "invalid request")
            else:
                response = server.handle(message)
        if response is not None:
            stdout.write(json.dumps(response, default=str) + "\n")
            stdout.flush()


def main() -> int:
    token = os.environ.get(TOKEN_ENV, "")
    if not token:
        sys.stderr.write(f"{TOKEN_ENV} is not set\n")
        return 2
    server = StdioMcpServer(token, get_session_factory())
    try:
        with get_session_factory()() as db:
            authenticate_client(db, token)
    except McpAuthError:
        sys.stderr.write("client credential is not valid\n")
        return 2
    serve(server, sys.stdin, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
