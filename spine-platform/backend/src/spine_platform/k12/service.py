"""K-12 generation: request (API), run (worker) and read (API). Phase E.

Rules follow the reference app/services/k12/service.py and app/api/routes/k12.py:
- Writers are CREATOR and ADMIN. Every other role is refused before anything is queued, and no
  model call happens in the request path.
- A run creates a NEW DRAFT version and its rows. Existing versions are never read for update, so
  approved and published content is untouched. No code path here sets a status other than DRAFT.
- Identifiers come from the request or the reference data. The model never mints an ID, URI or
  USMO text. USMO IDs are optional caller candidates; the request path supplies none, as the
  reference route does.
- Failures store a fixed code only. Provider text, prompts and stack text are never persisted or
  returned.

Known differences from the reference, recorded for the lead:
- The reference locks the Spine row with SELECT ... FOR UPDATE. The worker has no UPDATE grant on
  spines, so this port takes the advisory lock used by spine_platform.generation.service.
- K-12 extras (usmo_objectives, certificates) go to the target's own columns on spine_rows.
  usmo_id and the row's plain K-12 fields go to spine_rows.k12_fields.
- The source crawl stage is not ported here. The worker runs with no source extracts, so every
  entered standards URL reports as not read.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.export.national import NATIONAL_FIELDS, NATIONAL_HEADER
from spine_platform.generation.pipeline import ChatProvider
from spine_platform.jobs import queue
from spine_platform.jobs.queue import ClaimedJob
from spine_platform.k12.graph import run_k12
from spine_platform.k12.params import SOURCE_LINK_KEYS, K12Inputs
from spine_platform.spines import library as spine_library
from spine_platform.spines.authoring import validate_fields
from spine_platform.spines.core import CoreActor, CoreError
from spine_platform.taxonomy.service import K12_SUBJECT, active_names

JOB_KIND = "GENERATE_K12"
MAX_SETS = 20
MAX_SET_CHARS = 20_000  # mirrors the reference K12SetIn max_length
MAX_NAME_CHARS = 255  # mirrors the reference cluster, sub-cluster and pathway max_length
MAX_CODE_CHARS = 16  # mirrors the reference cluster_code and pathway_code max_length
MAX_URL_CHARS = 2_048
MAX_WARNINGS = 50
_WRITER_ROLES = frozenset({"CREATOR", "ADMIN"})
_SET_KEYS = frozenset({"foundation_standards", "target_credentials", "credential_blueprint"})
_TEXT_LIMITS: dict[str, int] = {
    "cluster": MAX_NAME_CHARS,
    "cluster_code": MAX_CODE_CHARS,
    "sub_cluster": MAX_NAME_CHARS,
    "pathway": MAX_NAME_CHARS,
    "pathway_code": MAX_CODE_CHARS,
}
# Fixed user-safe messages, keyed by code. Route layers map these; nothing else is shown.
K12_ERROR_MESSAGES: dict[str, str] = {
    "no_valid_rows": "no valid K-12 rows were produced",
    "contract_violation": "generated rows failed the national contract",
    "provider_unavailable": "generation is unavailable",
    "inputs_missing": "generation inputs are missing",
}
_NATIONAL_FROM_ROW: tuple[str, ...] = (
    "course_id_national",
    "national_cluster",
    "national_pathway",
    "competency_domain",
    "national_skill_statement",
)


class K12Error(Exception):
    """A fixed, user-safe code. The message is never provider or stack text."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _session(engine: Engine, tenant_id: uuid.UUID, user_id: uuid.UUID) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(tenant_id, user_id))


def _invalid(message: str) -> CoreError:
    return CoreError(422, "INVALID_INPUT", message)


def normalise_inputs(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and bound the form inputs. Returns the JSON-safe payload form of K12Inputs."""
    unknown = set(raw) - {
        "cluster",
        "cluster_code",
        "sub_cluster",
        "pathway",
        "pathway_code",
        "sets",
        "source_links",
    }
    if unknown:
        raise _invalid("unknown K-12 input")
    out: dict[str, Any] = {}
    for name, limit in _TEXT_LIMITS.items():
        value = raw.get(name, "")
        if not isinstance(value, str) or len(value) > limit:
            raise _invalid(f"{name} is too long or not text")
        out[name] = value.strip()
    out["sub_cluster"] = str(raw.get("sub_cluster", "") or "").strip()
    if len(out["sub_cluster"]) > MAX_NAME_CHARS:
        raise _invalid("sub_cluster is too long")

    sets = raw.get("sets", [])
    if not isinstance(sets, list) or len(sets) > MAX_SETS:
        raise _invalid(f"sets must be a list of at most {MAX_SETS} items")
    clean_sets: list[dict[str, str]] = []
    for item in sets:
        if not isinstance(item, Mapping) or set(item) - _SET_KEYS:
            raise _invalid("a standards set has an unknown field")
        entry: dict[str, str] = {}
        for key in _SET_KEYS:
            value = item.get(key, "")
            if not isinstance(value, str) or len(value) > MAX_SET_CHARS:
                raise _invalid(f"{key} is too long or not text")
            entry[key] = value
        clean_sets.append(entry)
    out["sets"] = clean_sets

    links = raw.get("source_links", {})
    if not isinstance(links, Mapping) or len(links) > len(SOURCE_LINK_KEYS):
        raise _invalid("source_links is not valid")
    clean_links: dict[str, str] = {}
    for key, url in links.items():
        if key not in SOURCE_LINK_KEYS or not isinstance(url, str) or len(url) > MAX_URL_CHARS:
            raise _invalid("source_links has an unknown key or a bad URL")
        clean_links[key] = url.strip()
    out["source_links"] = clean_links
    return out


def _to_inputs(payload: Mapping[str, Any]) -> K12Inputs:
    clean = normalise_inputs(payload)
    return K12Inputs(
        cluster=clean["cluster"],
        cluster_code=clean["cluster_code"],
        sub_cluster=clean["sub_cluster"],
        pathway=clean["pathway"],
        pathway_code=clean["pathway_code"],
        sets=clean["sets"],
        source_links=clean["source_links"],
    )


def request_k12(
    engine: Engine, actor: CoreActor, spine_id: uuid.UUID, inputs: Mapping[str, Any]
) -> dict[str, Any]:
    """Queue one K-12 generation run. Writers only; no model call happens here."""
    if not actor.roles.intersection(_WRITER_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    spine_library.require_spine_writer(engine, actor, spine_id)
    clean = normalise_inputs(inputs)
    payload = {
        "spine_id": str(spine_id),
        "inputs": clean,
        "requested_by": str(actor.user_id),
    }
    with _session(engine, actor.tenant_id, actor.user_id) as session, session.begin():
        job_id = queue.enqueue(
            session,
            kind=JOB_KIND,
            payload=payload,
            idempotency_key=f"k12:{uuid.uuid4()}",
        )
    return {"job_id": str(job_id), "status": "QUEUED"}


def read_k12_job(engine: Engine, actor: CoreActor, job_id: uuid.UUID) -> dict[str, Any]:
    """The requester, or an ADMIN, may read a K-12 job. Others get 404."""
    job = queue.read_job(engine, actor.tenant_id, job_id)
    if job is None or job["kind"] != JOB_KIND:
        raise CoreError(404, "NOT_FOUND", "not found")
    requested_by = (job["payload"] or {}).get("requested_by")
    if requested_by != str(actor.user_id) and "ADMIN" not in actor.roles:
        raise CoreError(404, "NOT_FOUND", "not found")
    return {
        "job_id": str(job["id"]),
        "status": job["status"],
        "attempts": job["attempts"],
        "max_attempts": job["max_attempts"],
        "result": job["result"],
    }


class _GuardedProvider:
    """Replaces any provider failure with a fixed code, so provider text never leaves here."""

    def __init__(self, provider: ChatProvider) -> None:
        self._provider = provider

    def complete(self, *, system: str, user: str) -> str:
        try:
            return self._provider.complete(system=system, user=user)
        except Exception:  # noqa: BLE001 - every provider failure maps to one fixed code
            raise K12Error("provider_unavailable") from None


def national_fields(row: Mapping[str, Any]) -> dict[str, str]:
    """The 14-column projection of one built K-12 row, validated by the national contract."""
    texts = {header: "" for header in NATIONAL_HEADER}
    for name, header in zip(NATIONAL_FIELDS, NATIONAL_HEADER, strict=True):
        if name in _NATIONAL_FROM_ROW:
            texts[header] = str(row.get(name) or "")
    try:
        return validate_fields(texts)
    except CoreError as exc:
        raise K12Error("contract_violation") from exc


def k12_extras(row: Mapping[str, Any]) -> dict[str, Any]:
    """K-12 fields outside the 14-column projection, as JSON-safe strings."""
    return {
        "fields": {str(k): str(v or "") for k, v in dict(row.get("k12_fields") or {}).items()},
        "usmo_id": str(row.get("usmo_id") or ""),
    }


def _certificates(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        str(set_key): {str(p): str(v or "") for p, v in dict(parts).items()}
        for set_key, parts in dict(row.get("certificates") or {}).items()
    }


def _subject_warnings(rows: list[dict[str, Any]], active: Mapping[str, str]) -> list[str]:
    """Flag subject names missing from the active K-12 taxonomy. Rows are kept."""
    if not active:
        return []
    names = {name.casefold() for name in active.values()} | set(active)
    unknown = sorted({str(r.get("competency_domain") or "") for r in rows} - names - {""})
    return [f"K-12 subject not in the active taxonomy: {name}" for name in unknown[:MAX_WARNINGS]]


def run_k12_job(engine: Engine, job: ClaimedJob, provider: ChatProvider) -> dict[str, Any]:
    spine_id = uuid.UUID(job.payload["spine_id"])
    requested_by = uuid.UUID(job.payload["requested_by"])
    inputs = _to_inputs(job.payload.get("inputs") or {})

    with _session(engine, job.tenant_id, requested_by) as session, session.begin():
        spine = session.execute(
            sa.text("SELECT id FROM spines WHERE id = :id"), {"id": spine_id}
        ).one_or_none()
        active = active_names(session, K12_SUBJECT)
    if spine is None:
        raise K12Error("inputs_missing")

    # The model call runs outside any database transaction, so no lock is held during it.
    run = run_k12(_GuardedProvider(provider), inputs)
    if not run.build.rows:
        raise K12Error("no_valid_rows")
    projections = [national_fields(row) for row in run.build.rows]
    warnings = [*run.warnings, *_subject_warnings(run.build.rows, active)]

    version_id = uuid.uuid4()
    with _session(engine, job.tenant_id, requested_by) as session, session.begin():
        session.execute(
            sa.text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"spine-version:{spine_id}"},
        )
        number = session.execute(
            sa.text(
                "SELECT COALESCE(MAX(version_number), 0) + 1 FROM spine_versions "
                "WHERE spine_id = :s"
            ),
            {"s": spine_id},
        ).scalar_one()
        session.execute(
            sa.text(
                "INSERT INTO spine_versions (id, tenant_id, spine_id, version_number, status, "
                "created_by, change_summary) "
                "VALUES (:id, :tenant, :s, :n, 'DRAFT', :user, :summary)"
            ),
            {
                "id": version_id,
                "tenant": job.tenant_id,
                "s": spine_id,
                "n": number,
                "user": requested_by,
                "summary": f"K-12 generation {job.id}",
            },
        )
        columns = ", ".join(NATIONAL_FIELDS)
        names = ", ".join(f":{c}" for c in NATIONAL_FIELDS)
        for position, (row, projection) in enumerate(
            zip(run.build.rows, projections, strict=True), start=1
        ):
            params: dict[str, Any] = dict(projection)
            params["suggested_instr_hours"] = int(params["suggested_instr_hours"] or 0)
            session.execute(
                sa.text(
                    "INSERT INTO spine_rows (id, tenant_id, spine_version_id, row_order, "
                    "certificates, k12_fields, usmo_objectives, "
                    f"{columns}) VALUES (:id, :tenant, :v, :pos, CAST(:certificates AS jsonb), "
                    "CAST(:k12_fields AS jsonb), CAST(:objectives AS jsonb), "
                    f"{names})"
                ),
                {
                    "id": uuid.uuid4(),
                    "tenant": job.tenant_id,
                    "v": version_id,
                    "pos": position,
                    "certificates": json.dumps(_certificates(row)),
                    "k12_fields": json.dumps(k12_extras(row)),
                    "objectives": json.dumps(list(row.get("usmo_objectives") or [])),
                    **params,
                },
            )
        session.execute(
            sa.text(
                "INSERT INTO audit_events (id, tenant_id, actor_id, action, entity_type, "
                "entity_id, spine_id, version_id, details) VALUES (:id, :tenant, :actor, "
                "'k12_generation_succeeded', 'spine_version', :entity, :spine, :version, "
                "CAST(:details AS jsonb))"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": job.tenant_id,
                "actor": requested_by,
                "entity": str(version_id),
                "spine": spine_id,
                "version": version_id,
                "details": json.dumps({"detail": f"rows={len(run.build.rows)}"}),
            },
        )
    return {
        "version_id": str(version_id),
        "row_count": len(run.build.rows),
        "warnings": warnings[:MAX_WARNINGS],
        "summary": run.summary.get("message", ""),
    }


def error_message(code: str) -> str:
    """Fixed user-safe text for a K-12 error code."""
    return K12_ERROR_MESSAGES.get(code, "K-12 generation failed")


__all__ = [
    "JOB_KIND",
    "K12Error",
    "error_message",
    "national_fields",
    "normalise_inputs",
    "read_k12_job",
    "request_k12",
    "run_k12_job",
]
