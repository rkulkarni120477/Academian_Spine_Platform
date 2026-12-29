"""MCP tool surface. Each handler calls only service-layer functions.

Read tools are available to both scopes. Write tools are listed and callable only for a
``write`` credential, and even then they create a proposal that a human must approve.
No tool approves, publishes, deletes directly, or mints a USMO, standard, catalog ID or URI.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.services.mcp import proposals, reads
from app.services.mcp.errors import McpInvalid
from app.services.mcp.models import McpClient

Handler = Callable[[Session, McpClient, dict[str, Any]], dict[str, Any]]


@dataclass(frozen=True)
class ToolDef:
    name: str
    description: str
    input_schema: dict[str, Any]
    write: bool
    handler: Handler


def _uuid(args: dict[str, Any], key: str) -> uuid.UUID:
    raw = args.get(key)
    if not isinstance(raw, str):
        raise McpInvalid(f"{key} is required")
    try:
        return uuid.UUID(raw)
    except ValueError as exc:
        raise McpInvalid(f"{key} must be a UUID") from exc


def _revision(args: dict[str, Any]) -> int:
    raw = args.get("expected_revision")
    if not isinstance(raw, int) or isinstance(raw, bool) or raw < 1:
        raise McpInvalid("expected_revision must be a positive integer")
    return raw


def _headers(raw: Any, key: str) -> dict[str, str]:
    if not isinstance(raw, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in raw.items()
    ):
        raise McpInvalid(f"{key} must be an object of column name to text value")
    return dict(raw)


def _list_spines(db: Session, client: McpClient, _args: dict[str, Any]) -> dict[str, Any]:
    return {"spines": reads.list_spines(db, client)}


def _get_rows(db: Session, client: McpClient, args: dict[str, Any]) -> dict[str, Any]:
    version_id = _uuid(args, "version_id") if args.get("version_id") else None
    return reads.get_rows(db, client, _uuid(args, "spine_id"), version_id)


def _get_proposal(db: Session, client: McpClient, args: dict[str, Any]) -> dict[str, Any]:
    proposal = proposals.get_client_proposal(db, client, _uuid(args, "proposal_id"))
    return proposals.proposal_to_dict(proposal)


def _propose_add(db: Session, client: McpClient, args: dict[str, Any]) -> dict[str, Any]:
    proposal = proposals.propose_add(
        db,
        client,
        spine_id=_uuid(args, "spine_id"),
        version_id=_uuid(args, "version_id"),
        headers=_headers(args.get("row"), "row"),
    )
    return proposals.proposal_to_dict(proposal)


def _propose_update(db: Session, client: McpClient, args: dict[str, Any]) -> dict[str, Any]:
    proposal = proposals.propose_update(
        db,
        client,
        spine_id=_uuid(args, "spine_id"),
        version_id=_uuid(args, "version_id"),
        row_id=_uuid(args, "row_id"),
        expected_revision=_revision(args),
        changes=_headers(args.get("changes"), "changes"),
    )
    return proposals.proposal_to_dict(proposal)


def _propose_delete(db: Session, client: McpClient, args: dict[str, Any]) -> dict[str, Any]:
    proposal = proposals.propose_delete(
        db,
        client,
        spine_id=_uuid(args, "spine_id"),
        version_id=_uuid(args, "version_id"),
        row_id=_uuid(args, "row_id"),
        expected_revision=_revision(args),
    )
    return proposals.proposal_to_dict(proposal)


_IDS = {"type": "string", "format": "uuid"}

TOOLS: tuple[ToolDef, ...] = (
    ToolDef(
        name="list_spines",
        description="List Spines visible to this credential, with their visible versions.",
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
        write=False,
        handler=_list_spines,
    ),
    ToolDef(
        name="get_rows",
        description=(
            "Rows of a Spine version. Without version_id, returns the published version. "
            "A read credential sees published versions only."
        ),
        input_schema={
            "type": "object",
            "properties": {"spine_id": _IDS, "version_id": _IDS},
            "required": ["spine_id"],
            "additionalProperties": False,
        },
        write=False,
        handler=_get_rows,
    ),
    ToolDef(
        name="get_proposal_status",
        description="Status of one of this credential's own write proposals.",
        input_schema={
            "type": "object",
            "properties": {"proposal_id": _IDS},
            "required": ["proposal_id"],
            "additionalProperties": False,
        },
        write=False,
        handler=_get_proposal,
    ),
    ToolDef(
        name="propose_row_add",
        description=(
            "Propose a new row in an editable version. Creates a proposal only; a human must "
            "approve it before anything is written. Use the 14 CSV column names."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "spine_id": _IDS,
                "version_id": _IDS,
                "row": {"type": "object", "additionalProperties": {"type": "string"}},
            },
            "required": ["spine_id", "version_id", "row"],
            "additionalProperties": False,
        },
        write=True,
        handler=_propose_add,
    ),
    ToolDef(
        name="propose_row_update",
        description=(
            "Propose changes to one row. expected_revision must equal the row's current "
            "content_revision. Creates a proposal only; a human must approve it."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "spine_id": _IDS,
                "version_id": _IDS,
                "row_id": _IDS,
                "expected_revision": {"type": "integer", "minimum": 1},
                "changes": {"type": "object", "additionalProperties": {"type": "string"}},
            },
            "required": ["spine_id", "version_id", "row_id", "expected_revision", "changes"],
            "additionalProperties": False,
        },
        write=True,
        handler=_propose_update,
    ),
    ToolDef(
        name="propose_row_delete",
        description="Propose deleting one row. Creates a proposal only; a human must approve it.",
        input_schema={
            "type": "object",
            "properties": {
                "spine_id": _IDS,
                "version_id": _IDS,
                "row_id": _IDS,
                "expected_revision": {"type": "integer", "minimum": 1},
            },
            "required": ["spine_id", "version_id", "row_id", "expected_revision"],
            "additionalProperties": False,
        },
        write=True,
        handler=_propose_delete,
    ),
)

TOOLS_BY_NAME: dict[str, ToolDef] = {tool.name: tool for tool in TOOLS}


def tools_for(client: McpClient) -> tuple[ToolDef, ...]:
    """Tools this credential may see and call."""
    if client.scope == "write":
        return TOOLS
    return tuple(tool for tool in TOOLS if not tool.write)
