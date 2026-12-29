"""K-12 generation endpoint. Every route depends on ``Principal_`` (deny by default).

The request carries only application-supplied form inputs. No ID, URI or USMO text is minted by
the client or the model here. The result is a NEW DRAFT version; approval and publish stay human.
"""

from __future__ import annotations

import uuid
from typing import NoReturn

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import AppSettings, DbSession, Principal_
from app.services.k12.params import K12Inputs
from app.services.k12.service import K12ServiceError, generate_k12_draft
from app.services.llm.provider import ProviderError, build_provider
from app.services.spine import authoring
from app.services.spine.authoring import ForbiddenError, NotFoundError, SpineError

router = APIRouter(tags=["k12"])

# Fixed user-safe messages. Provider, stack and SQL text never reach the response.
_K12_ERROR_DETAIL: dict[str, tuple[int, str]] = {
    "no_valid_rows": (status.HTTP_422_UNPROCESSABLE_ENTITY, "no valid K-12 rows were produced"),
    "contract_violation": (
        status.HTTP_422_UNPROCESSABLE_ENTITY,
        "generated rows failed the national contract",
    ),
}


class K12SetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    foundation_standards: str = Field(default="", max_length=20000)
    target_credentials: str = Field(default="", max_length=20000)
    credential_blueprint: str = Field(default="", max_length=20000)


class K12GenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cluster: str = Field(default="", max_length=255)
    cluster_code: str = Field(default="", max_length=16)
    sub_cluster: str = Field(default="", max_length=255)
    pathway: str = Field(default="", max_length=255)
    pathway_code: str = Field(default="", max_length=16)
    sets: list[K12SetIn] = Field(default_factory=list, max_length=20)
    source_links: dict[str, str] = Field(default_factory=dict, max_length=20)


class K12GenerationOut(BaseModel):
    version_id: uuid.UUID
    version_number: int
    status: str
    row_count: int
    warnings: list[str]


def _spine_error(exc: SpineError) -> NoReturn:
    mapping: dict[type[SpineError], int] = {
        NotFoundError: status.HTTP_404_NOT_FOUND,
        ForbiddenError: status.HTTP_403_FORBIDDEN,
    }
    code = mapping.get(type(exc), status.HTTP_400_BAD_REQUEST)
    detail = "not found" if code == status.HTTP_404_NOT_FOUND else "forbidden"
    raise HTTPException(status_code=code, detail=detail) from exc


def _inputs(body: K12GenerationRequest) -> K12Inputs:
    return K12Inputs(
        cluster=body.cluster,
        cluster_code=body.cluster_code,
        sub_cluster=body.sub_cluster,
        pathway=body.pathway,
        pathway_code=body.pathway_code,
        sets=[s.model_dump() for s in body.sets],
        source_links=dict(body.source_links),
    )


@router.post(
    "/api/v1/spines/{spine_id}/k12-generation",
    response_model=K12GenerationOut,
    status_code=status.HTTP_201_CREATED,
)
def request_k12_generation(
    spine_id: uuid.UUID,
    body: K12GenerationRequest,
    principal: Principal_,
    db: DbSession,
    settings: AppSettings,
) -> K12GenerationOut:
    try:
        spine = authoring.get_spine(db, principal, spine_id)
        # require_writer runs inside the service before any model call, so a denied caller
        # never reaches the provider. The check above only resolves the spine.
        provider = build_provider(settings, "generation")
        result = generate_k12_draft(db, principal, spine, provider, inputs=_inputs(body))
    except SpineError as exc:
        _spine_error(exc)
    except ProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="generation is unavailable",
        ) from exc
    except K12ServiceError as exc:
        code, detail = _K12_ERROR_DETAIL.get(
            exc.code, (status.HTTP_422_UNPROCESSABLE_ENTITY, "K-12 generation failed")
        )
        raise HTTPException(status_code=code, detail=detail) from exc
    return K12GenerationOut(
        version_id=result.version.id,
        version_number=result.version.version_number,
        status=str(result.version.status.value),
        row_count=result.row_count,
        warnings=list(result.warnings),
    )


__all__ = ["K12GenerationRequest", "router"]
