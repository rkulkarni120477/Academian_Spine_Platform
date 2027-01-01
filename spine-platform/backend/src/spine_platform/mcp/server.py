"""MCP server mounted on the API at /mcp (Phase G).

Authentication uses the API's own bearer tokens and tenant rules (the same AuthService that the
REST routes use), so an MCP call cannot do anything a REST call could not. Each tool call runs in a
tenant-scoped session. Writes are not exposed yet: they arrive as proposals with human approval.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy.engine import Engine
from starlette.responses import JSONResponse

from spine_platform.mcp import reads, replace, unpack, writes
from spine_platform.spines.core import CoreActor, CoreError

# Same 32 MiB body limit as the reference: a confirmed batch can be larger than the SDK default.
MAX_MCP_REQUEST_BODY_BYTES = 32 * 1024 * 1024

INSTRUCTIONS = (
    "Read spines for the signed-in user's tenant. Use get_spine, list_subjects and find_rows "
    "to locate rows, then get_rows for full content. Every read is limited to the tenant and "
    "role of the signed-in user. Writes are not available through this server yet."
)


class MCPAuthError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


@dataclass(frozen=True)
class MCPContext:
    engine: Engine
    actor: CoreActor


_current: ContextVar[MCPContext | None] = ContextVar("mcp_context", default=None)
# authenticate(token, host=..., tenant_header=...) -> MCPContext, or raises MCPAuthError.
Authenticate = Callable[..., MCPContext]


class MCPAuthMiddleware:
    """Deny by default: every /mcp request needs exactly one valid bearer token."""

    def __init__(self, app: Any, authenticate: Authenticate) -> None:
        self.app = app
        self.authenticate = authenticate

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        raw = scope.get("headers", [])
        authorization = [v.decode("latin1") for k, v in raw if k == b"authorization"]
        hosts = [v.decode("latin1") for k, v in raw if k == b"host"]
        tenants = [v.decode("latin1") for k, v in raw if k == b"x-tenant-id"]
        try:
            if len(hosts) != 1 or len(tenants) > 1:
                raise MCPAuthError(403, "TENANT_DENIED", "Tenant access denied")
            parts = authorization[0].split() if len(authorization) == 1 else []
            if len(parts) != 2 or parts[0].lower() != "bearer":
                raise MCPAuthError(401, "AUTH_REQUIRED", "Authentication required")
            context = self.authenticate(
                parts[1], host=hosts[0].lower(), tenant_header=tenants[0] if tenants else None
            )
        except MCPAuthError as exc:
            response = JSONResponse(
                {"error": exc.code, "message": exc.message}, status_code=exc.status
            )
            await response(scope, receive, send)
            return
        token = _current.set(context)
        try:
            await self.app(scope, receive, send)
        finally:
            _current.reset(token)


def _run(fn: Callable[[Engine, CoreActor], dict[str, Any]]) -> dict[str, Any]:
    context = _current.get()
    if context is None:
        return {"error": "AUTH_REQUIRED", "message": "Authentication required"}
    try:
        return fn(context.engine, context.actor)
    except CoreError as exc:
        return {"error": exc.code, "message": exc.message}
    except ValueError as exc:
        return {"error": "VALIDATION_FAILED", "message": str(exc)}


def _uuid(value: str, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError(f"{field} is not a UUID") from exc


def build_mcp(authenticate: Authenticate) -> tuple[MCPAuthMiddleware, Any]:
    """Return (ASGI app for /mcp, session manager whose run() the app lifespan enters)."""
    server = MCPServer("Academian spine platform", instructions=INSTRUCTIONS)

    @server.tool(description="Read a spine's name, status, current version, and row count.")
    def get_spine(spine_id: str) -> dict[str, Any]:
        return _run(
            lambda engine, actor: reads.get_spine(engine, actor, _uuid(spine_id, "spine_id"))
        )

    @server.tool(description="List each subject on the current version and how many rows use it.")
    def list_subjects(spine_id: str) -> dict[str, Any]:
        return _run(
            lambda engine, actor: reads.list_subjects(engine, actor, _uuid(spine_id, "spine_id"))
        )

    @server.tool(
        description=(
            f"Find up to {reads.LOOKUP_CAP} rows by subject, row_order numbers, or a short search."
        )
    )
    def find_rows(
        spine_id: str,
        subject: str | None = None,
        row_orders: list[int] | None = None,
        query: str | None = None,
    ) -> dict[str, Any]:
        return _run(
            lambda engine, actor: reads.find_rows(
                engine,
                actor,
                _uuid(spine_id, "spine_id"),
                subject=subject,
                row_orders=row_orders,
                query=query,
            )
        )

    @server.tool(
        description=f"Load full rows for at most {reads.LOOKUP_CAP} row ids on the current version."
    )
    def get_rows(spine_id: str, row_ids: list[str]) -> dict[str, Any]:
        return _run(
            lambda engine, actor: reads.get_rows(
                engine,
                actor,
                _uuid(spine_id, "spine_id"),
                [_uuid(row_id, "row_id") for row_id in row_ids],
            )
        )

    @server.tool(
        description=(
            "Open an unpack cursor on the current draft version. Omit subject for the whole spine. "
            f"Returns the open cursor if it is the same request. "
            f"Batches are {unpack.BATCH_SIZE} rows."
        )
    )
    def start_unpack_session(spine_id: str, subject: str | None = None) -> dict[str, Any]:
        return _run(
            lambda engine, actor: unpack.start_session(
                engine, actor, _uuid(spine_id, "spine_id"), subject
            )
        )

    @server.tool(
        description=(
            f"Return the next {unpack.BATCH_SIZE} source rows of your open cursor, "
            "or the same batch "
            "if it is not committed yet. Stop when remaining_source_rows is 0."
        )
    )
    def get_next_batch(session_id: str) -> dict[str, Any]:
        return _run(
            lambda engine, actor: unpack.get_next_batch(
                engine, actor, _uuid(session_id, "session_id")
            )
        )

    @server.tool(description="Show how many batches are committed and how many source rows remain.")
    def get_session_progress(session_id: str) -> dict[str, Any]:
        return _run(
            lambda engine, actor: unpack.progress(engine, actor, _uuid(session_id, "session_id"))
        )

    @server.tool(description="Stop your open cursor. Nothing is written by aborting.")
    def abort_session(session_id: str) -> dict[str, Any]:
        return _run(
            lambda engine, actor: unpack.abort_session(
                engine, actor, _uuid(session_id, "session_id")
            )
        )

    @server.tool(
        description=(
            "Propose an overwrite of existing rows (draft versions only). Every row needs its id "
            "and all national fields. Nothing is written until a human approves the exact change. "
            "Pass expected_revision from the read."
        )
    )
    def update_rows(
        spine_id: str, expected_revision: int, rows: list[dict[str, Any]]
    ) -> dict[str, Any]:
        return _run(
            lambda engine, actor: writes.propose_update_rows(
                engine, actor, _uuid(spine_id, "spine_id"), expected_revision, rows
            )
        )

    @server.tool(
        description=(
            "Propose deleting every row of the named subjects, then renumbering the rest (draft "
            "versions only). Nothing is deleted until a human approves the exact change. Pass "
            "expected_revision from the read."
        )
    )
    def delete_subjects(
        spine_id: str, expected_revision: int, subjects: list[str]
    ) -> dict[str, Any]:
        return _run(
            lambda engine, actor: writes.propose_delete_subjects(
                engine, actor, _uuid(spine_id, "spine_id"), expected_revision, subjects
            )
        )

    @server.tool(
        description=(
            "Replace an explicit set of rows (draft versions only). Source rows left out of rows "
            "are deleted. Rows without an id are added with new course IDs. Nothing is written "
            "until a human approves the exact change. Pass expected_revision from the read."
        )
    )
    def replace_selected_rows(
        spine_id: str,
        expected_revision: int,
        source_row_ids: list[str],
        rows: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return _run(
            lambda engine, actor: replace.propose_replace_rows(
                engine,
                actor,
                _uuid(spine_id, "spine_id"),
                expected_revision,
                source_row_ids,
                rows,
            )
        )

    @server.tool(
        description=(
            "Propose committing the open batch of an unpack session. Nothing is written until a "
            "human approves the exact change, and the cursor advances only when it is applied."
        )
    )
    def commit_batch(session_id: str, batch_id: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
        return _run(
            lambda engine, actor: replace.propose_commit_batch(
                engine,
                actor,
                _uuid(session_id, "session_id"),
                _uuid(batch_id, "batch_id"),
                rows,
            )
        )

    app = server.streamable_http_app(
        streamable_http_path="/",
        json_response=True,
        stateless_http=True,
        # Host checks are done by AuthService (API host or tenant subdomain only).
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        max_request_body_size=MAX_MCP_REQUEST_BODY_BYTES,
    )
    return MCPAuthMiddleware(app, authenticate), server.session_manager
