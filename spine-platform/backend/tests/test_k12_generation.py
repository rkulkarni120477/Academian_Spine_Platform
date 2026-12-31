"""K-12 generation (Phase E): request, worker run, read, and the pure port on real PostgreSQL.

A fake provider replaces the model. No network is used. The API fixture seeds tenants, users and
spines; the worker runs through run_k12_job with a ClaimedJob built from the stored payload.
"""

import json
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    DRAFT_SPINE,
    DRAFT_VERSION,
    OTHER_CREATOR,
    OTHER_SPINE,
    SME,
    TENANT_A,
    TENANT_B,
    VIEWER,
    api,
)
from test_tenancy import runtime

from spine_platform.export.national import NATIONAL_FIELDS
from spine_platform.jobs import queue
from spine_platform.jobs.queue import ClaimedJob
from spine_platform.k12 import service as k12
from spine_platform.k12.rows import extract_k12_rows
from spine_platform.k12.subjects import normalize_k12_subject
from spine_platform.spines.core import CoreActor, CoreError
from spine_platform.taxonomy.service import K12_SUBJECT

SRC = Path(__file__).resolve().parents[1] / "src" / "spine_platform" / "k12"
SECRET = "provider-secret-abc123"


class FakeProvider:
    def __init__(self, reply: str | None = None, error: Exception | None = None):
        self.reply = reply
        self.error = error
        self.calls = 0

    def complete(self, *, system, user):  # noqa: ARG002
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.reply


def _reply(*usmos: str, subject: str = "Networking") -> str:
    rows = [{"k12_subject": subject, "usmo": usmo, "objectives": [], "refs": []} for usmo in usmos]
    return json.dumps({"rows": rows})


DEFAULT_USMOS = ("Compare network topologies.", "Configure a home router.")
INPUTS = {
    "cluster": "Information Technology",
    "cluster_code": "IT",
    "pathway": "Networking",
    "pathway_code": "NET",
    "sets": [
        {"foundation_standards": "Networks", "target_credentials": "", "credential_blueprint": ""}
    ],
    "source_links": {},
}
CREATOR_ACTOR = CoreActor(CREATOR, TENANT_A, "CREATOR")
ADMIN_ACTOR = CoreActor(CREATOR, TENANT_A, "ADMIN")


def _engine(database, user="test_api"):
    return runtime(database, user)


def _request(database, actor=CREATOR_ACTOR, spine=DRAFT_SPINE, inputs=INPUTS):
    engine = _engine(database)
    try:
        return k12.request_k12(engine, actor, spine, inputs)
    finally:
        engine.dispose()


def _run(database, job_id, provider, tenant=TENANT_A):
    engine = _engine(database, "test_worker")
    try:
        payload = queue.read_job(_engine(database), tenant, uuid.UUID(job_id))["payload"]
        job = ClaimedJob(
            id=uuid.UUID(job_id),
            tenant_id=tenant,
            kind=k12.JOB_KIND,
            payload=payload,
            attempts=1,
            max_attempts=3,
            lease_owner="test-worker",
        )
        return k12.run_k12_job(engine, job, provider)
    finally:
        engine.dispose()


def _versions(database, spine):
    with database.begin() as c:
        return (
            c.execute(
                sa.text(
                    "SELECT version_number, status::text AS status, id FROM spine_versions "
                    "WHERE spine_id = :s ORDER BY version_number"
                ),
                {"s": spine},
            )
            .mappings()
            .all()
        )


def _row_count(database, version):
    with database.begin() as c:
        return c.execute(
            sa.text("SELECT count(*) FROM spine_rows WHERE spine_version_id = :v"), {"v": version}
        ).scalar_one()


def test_writer_can_request_and_viewer_and_sme_cannot(api, database):  # noqa: F811
    queued = _request(database)
    assert queued["status"] == "QUEUED"
    uuid.UUID(queued["job_id"])
    for role, user in [("VIEWER", VIEWER), ("SME_REVIEWER", SME)]:
        with pytest.raises(CoreError) as denied:
            _request(database, actor=CoreActor(user, TENANT_A, role))
        assert denied.value.status_code == 403


def test_other_tenant_cannot_request(api, database):  # noqa: F811
    other = CoreActor(OTHER_CREATOR, TENANT_B, "CREATOR")
    with pytest.raises(CoreError) as denied:
        _request(database, actor=other, spine=DRAFT_SPINE)
    assert denied.value.status_code == 404
    with pytest.raises(CoreError) as denied:
        _request(database, actor=CREATOR_ACTOR, spine=OTHER_SPINE)
    assert denied.value.status_code == 404


def test_admin_can_request(api, database):  # noqa: F811
    assert _request(database, actor=ADMIN_ACTOR)["status"] == "QUEUED"


def test_request_inputs_are_bounded(api, database):  # noqa: F811
    too_many = {**INPUTS, "sets": [{"foundation_standards": "x"}] * 21}
    with pytest.raises(CoreError) as exc:
        _request(database, inputs=too_many)
    assert exc.value.status_code == 422
    too_long = {**INPUTS, "pathway": "p" * 256}
    with pytest.raises(CoreError):
        _request(database, inputs=too_long)
    bad_key = {**INPUTS, "source_links": {"nowhere": "https://example.invalid"}}
    with pytest.raises(CoreError):
        _request(database, inputs=bad_key)


def test_worker_creates_a_new_draft_and_leaves_existing_versions(api, database):  # noqa: F811
    job = _request(database)["job_id"]
    provider = FakeProvider(reply=_reply(*DEFAULT_USMOS))
    result = _run(database, job, provider)

    assert provider.calls >= 1
    versions = _versions(database, DRAFT_SPINE)
    assert [v["version_number"] for v in versions] == [1, 2]
    assert versions[1]["status"] == "DRAFT"
    assert _row_count(database, versions[1]["id"]) == 2
    assert _row_count(database, DRAFT_VERSION) == 1  # original draft untouched
    assert result["version_id"] == str(versions[1]["id"])
    assert result["row_count"] == 2

    with database.begin() as c:
        row = (
            c.execute(
                sa.text(
                    "SELECT course_id_national, national_cluster, national_skill_statement, "
                    "usmo_objectives, k12_fields, certificates FROM spine_rows "
                    "WHERE spine_version_id = :v ORDER BY row_order LIMIT 1"
                ),
                {"v": versions[1]["id"]},
            )
            .mappings()
            .one()
        )
    assert row["course_id_national"] == "K12-IT-NET-001"
    assert row["national_cluster"] == "Information Technology"
    assert row["national_skill_statement"] == "Compare network topologies."
    assert row["usmo_objectives"] == ["Compare network topologies."]
    assert row["certificates"] == {}
    assert row["k12_fields"]["usmo_id"] == ""  # no registry candidate: blank, never minted


def test_code_sets_no_in_review_approved_or_published(api, database):  # noqa: F811
    job = _request(database)["job_id"]
    _run(database, job, FakeProvider(reply=_reply(*DEFAULT_USMOS)))
    statuses = {v["status"] for v in _versions(database, DRAFT_SPINE) if v["version_number"] > 1}
    assert statuses == {"DRAFT"}
    source = (SRC / "service.py").read_text(encoding="utf-8")
    for forbidden in ("IN_REVIEW", "APPROVED", "PUBLISHED"):
        assert forbidden not in source


def test_contract_violation_is_rejected_and_writes_nothing(api, database):  # noqa: F811
    job = _request(database)["job_id"]
    too_long = "Compare network topologies. " + "x" * 4_000
    with pytest.raises(k12.K12Error) as exc:
        _run(database, job, FakeProvider(reply=_reply(too_long)))
    assert exc.value.code == "contract_violation"
    assert [v["version_number"] for v in _versions(database, DRAFT_SPINE)] == [1]


def test_provider_failure_gives_a_fixed_error_without_provider_text(api, database):  # noqa: F811
    job = _request(database)["job_id"]
    with pytest.raises(k12.K12Error) as exc:
        _run(database, job, FakeProvider(error=RuntimeError(SECRET)))
    assert exc.value.code == "provider_unavailable"
    assert SECRET not in str(exc.value)
    assert SECRET not in k12.error_message(exc.value.code)
    assert [v["version_number"] for v in _versions(database, DRAFT_SPINE)] == [1]


def test_reply_with_no_rows_is_no_valid_rows(api, database):  # noqa: F811
    job = _request(database)["job_id"]
    with pytest.raises(k12.K12Error) as exc:
        _run(database, job, FakeProvider(reply="I cannot help with that."))
    assert exc.value.code == "no_valid_rows"


def test_subject_lookup_uses_the_taxonomy_helper(api, database, monkeypatch):  # noqa: F811
    calls = []

    def fake_active_names(session, taxonomy_type):
        calls.append(taxonomy_type)
        return {"NET": "Networking"}

    monkeypatch.setattr(k12, "active_names", fake_active_names)
    job = _request(database)["job_id"]
    result = _run(
        database,
        job,
        FakeProvider(reply=_reply("Compare network topologies.", subject="Databases")),
    )
    assert calls == [K12_SUBJECT]
    assert "K-12 subject not in the active taxonomy: Databases" in result["warnings"]


def test_read_is_visible_to_the_requester_and_admins_only(api, database):  # noqa: F811
    job = _request(database)["job_id"]
    engine = _engine(database)
    try:
        body = k12.read_k12_job(engine, CREATOR_ACTOR, uuid.UUID(job))
        assert body["status"] == "QUEUED"
        with pytest.raises(CoreError) as denied:
            k12.read_k12_job(engine, CoreActor(SME, TENANT_A, "SME_REVIEWER"), uuid.UUID(job))
        assert denied.value.status_code == 404
        with pytest.raises(CoreError):
            k12.read_k12_job(engine, CoreActor(OTHER_CREATOR, TENANT_B, "CREATOR"), uuid.UUID(job))
        with pytest.raises(CoreError):
            k12.read_k12_job(engine, CREATOR_ACTOR, uuid.uuid4())
    finally:
        engine.dispose()


def test_extract_drops_unknown_refs_and_duplicate_usmos():
    warnings: list[str] = []
    reply = json.dumps(
        {
            "rows": [
                {"k12_subject": "A", "usmo": "Compare x.", "objectives": [], "refs": ["ZZ9"]},
                {"k12_subject": "A", "usmo": "compare  X.", "objectives": [], "refs": []},
            ]
        }
    )
    rows = extract_k12_rows(reply, {}, warnings)
    assert len(rows) == 1
    assert any("ZZ9" in w for w in warnings)


def test_subject_normalisation_strips_outline_markers():
    assert normalize_k12_subject("1. Domain Networking") == "Networking"
    assert normalize_k12_subject("Software Development Career Cluster") == ""


def test_national_projection_is_the_14_column_contract():
    projection = k12.national_fields({"course_id_national": "K12-X-Y-001", "usmo_id": "ignored"})
    assert set(projection) == set(NATIONAL_FIELDS)
    assert projection["course_id_national"] == "K12-X-Y-001"
