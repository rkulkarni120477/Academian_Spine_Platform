"""Admin input generator endpoints (reference: input_generator/router.py).

Admin only (deny by default). Output is returned in the response body and is never stored.
Ollama is available here and nowhere else (ADR-009).
"""

from __future__ import annotations

from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel

from app.api.deps import AppSettings, require_roles
from app.db.models import MembershipRole
from app.services.identity import Principal
from app.services.input_generator.derive import (
    MAX_PROMPT_CHARS,
    MAX_UPLOAD_BYTES,
    derive_from_prompt,
    parse_field_spec,
)
from app.services.input_generator.providers import admin_input_provider
from app.services.input_generator.tables import SUPPORTED_SUFFIXES, read_table
from app.services.llm.provider import ProviderError

router = APIRouter(prefix="/api/v1/input-generator", tags=["input-generator"])

ADMIN_ONLY: Final = Depends(require_roles(MembershipRole.ADMIN))
AdminPrincipal = Annotated[Principal, ADMIN_ONLY]


class InputGeneratorInfo(BaseModel):
    provider: str
    default_fields: list[str]


class InputGeneratorResult(BaseModel):
    input: dict[str, str]
    field_descriptions: dict[str, str]
    notes: str
    empty_fields: list[str]
    ignored_fields: list[str]
    metadata: dict[str, Any]


def _provider_name(settings: AppSettings) -> str:
    return "ollama" if settings.ollama_base_url and settings.ollama_model else "bedrock"


@router.get("", response_model=InputGeneratorInfo)
def input_generator_info(_: AdminPrincipal, settings: AppSettings) -> InputGeneratorInfo:
    return InputGeneratorInfo(provider=_provider_name(settings), default_fields=[])


@router.post(
    "",
    response_model=InputGeneratorResult,
    status_code=status.HTTP_201_CREATED,
)
def create_input_json(
    _: AdminPrincipal,
    settings: AppSettings,
    file: Annotated[UploadFile, File(description="Spine sheet, .xlsx or .csv")],
    prompt: Annotated[str, Form(max_length=MAX_PROMPT_CHARS)],
    fields: Annotated[
        str | None, Form(description="Optional field names, with optional meanings")
    ] = None,
) -> InputGeneratorResult:
    """Create the input JSON from a sheet and a prompt. The result is returned, never stored."""
    name = (file.filename or "upload").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    suffix = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if suffix not in SUPPORTED_SUFFIXES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Upload a .xlsx or .csv file")
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "The file is too large")
    if not content:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The uploaded file is empty")
    names, notes = parse_field_spec(fields)
    try:
        columns, rows = read_table(content, suffix)
        result = derive_from_prompt(
            provider=admin_input_provider(settings),
            file_name=name,
            columns=columns,
            rows=rows,
            prompt=prompt,
            fields=names or None,
            field_notes=notes,
        )
    except ValueError as exc:  # includes DeriveError: safe, admin-facing messages
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc
    return InputGeneratorResult(**result)
