"""Enrichment (Phase E): request, worker proposals, human gate, evidence and tenant isolation.

Real PostgreSQL on a disposable cluster with synthetic data. A fake provider replaces the model.
"""

import json
import uuid

import pytest
import sqlalchemy as sa
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    DRAFT_SPINE,
    OTHER_CREATOR,
    PUBLISHED_SPINE,
    PUBLISHED_VERSION,
    SME,
    TENANT_A,
    TENANT_B,
    VIEWER,
    api,
)
from test_tenancy import runtime

from spine_platform.agents import governance
from spine_platform.agents.governance import GovernanceError
from spine_platform.enrichment import service
from spine_platform.enrichment.graph import (
    Candidate,
    EnrichmentModelError,
    run_enrichment,
    validate_entries,
)
from spine_platform.export.national import NATIONAL_FIELDS
from spine_platform.jobs import queue
from spine_platform.spines.core import CoreActor, CoreError

ADMIN = uuid.UUID("60000000-0000-4000-8000-0000000000a1")
HUMAN = uuid.UUID("81000000-0000-4000-8000-0000000000e1")
ENRICH_SPINE = uuid.UUID("70000000-0000-4000-8000-0000000000e1")
ENRICH_VERSION = uuid.UUID("71000000-0000-4000-8000-0000000000e1")
CATALOG_A = uuid.UUID("c0000000-0000-4000-8000-0000000000a1")
CATALOG_B = uuid.UUID("c0000000-0000-4000-8000-0000000000b1")
ITEM_TITLE = "Explain how exam objective EXAM-100 applies to cluster outcomes"
ROW_1 = uuid.UUID("72000000-0000-4000-8000-0000000000e1")
ROW_2 = uuid.UUID("72000000-0000-4000-8000-0000000000e2")


class FakeProvider:
    def __init__(self, reply=None, error=None):
        self.reply = reply
        self.error = error
        self.calls = 0

    def complete(self, *, system, user):  # noqa: ARG002
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.reply


def _actor(user, tenant, role):
    return CoreActor(user_id=user, tenant_id=tenant, role=role)


@pytest.fixture
def world(api, database):  # noqa: F811 - api seeds tenants, users and spines
    with database.begin() as c:
        c.execute(sa.text("SET LOCAL session_replication_role = replica"))
        c.execute(
            sa.text(
                "INSERT INTO users (id, email, name, role, cognito_sub, is_active) VALUES "
                "(:id, 'admin@local.invalid', 'Admin', CAST('ADMIN' AS user_role), :sub, true)"
            ),
            {"id": ADMIN, "sub": str(ADMIN)},
        )
        c.execute(
            sa.text(
                "INSERT INTO tenant_memberships (tenant_id, user_id, role, is_active) "
                "VALUES (:t, :u, 'ADMIN', true)"
            ),
            {"t": TENANT_A, "u": ADMIN},
        )
        c.execute(
            sa.text(
                "INSERT INTO users (id, email, name, role, cognito_sub, is_active) VALUES "
                "(:id, 'human@local.invalid', 'Human', CAST('ADMIN' AS user_role), :sub, true)"
            ),
            {"id": HUMAN, "sub": str(HUMAN)},
        )
        c.execute(
            sa.text(
                "INSERT INTO tenant_memberships (tenant_id, user_id, role, is_active) "
                "VALUES (:t, :u, 'ADMIN', true)"
            ),
            {"t": TENANT_A, "u": HUMAN},
        )
        c.execute(
            sa.text(
                "INSERT INTO spines (id, tenant_id, name, cluster, cluster_code, pathway, "
                "pathway_code, status, created_by) VALUES (:id, :t, 'Enrich', 'c', 'c', 'p', "
                "'p', CAST('DRAFT' AS spine_status), :owner)"
            ),
            {"id": ENRICH_SPINE, "t": TENANT_A, "owner": CREATOR},
        )
        c.execute(
            sa.text(
                "INSERT INTO spine_versions (id, tenant_id, spine_id, version_number, status, "
                "created_by) VALUES (:id, :t, :s, 1, CAST('DRAFT' AS spine_status), :owner)"
            ),
            {"id": ENRICH_VERSION, "t": TENANT_A, "s": ENRICH_SPINE, "owner": CREATOR},
        )
        for row_id, order, course, exam, foundation in [
            (ROW_1, 1, "ENR-1", "", ""),
            (ROW_2, 2, "ENR-2", "EXISTING-OBJ", ""),
        ]:
            values = {name: f"v-{name}" for name in NATIONAL_FIELDS}
            values.update(
                course_id_national=course,
                exam_objective_id=exam,
                foundation_standard_ref=foundation,
                suggested_instr_hours=12,
            )
            columns = ", ".join(NATIONAL_FIELDS)
            placeholders = ", ".join(f":{name}" for name in NATIONAL_FIELDS)
            c.execute(
                sa.text(
                    "INSERT INTO spine_rows (id, tenant_id, spine_version_id, row_order, "
                    f"certificates, {columns}) VALUES (:id, :t, :v, :o, '[]', {placeholders})"
                ),
                {"id": row_id, "t": TENANT_A, "v": ENRICH_VERSION, "o": order, **values},
            )
        for catalog, tenant, label in [(CATALOG_A, TENANT_A, "a"), (CATALOG_B, TENANT_B, "b")]:
            owner = CREATOR if tenant == TENANT_A else OTHER_CREATOR
            c.execute(
                sa.text(
                    "INSERT INTO tenant_catalog_versions (id, tenant_id, catalog_key, "
                    "version_label, status, created_by, activated_at) VALUES (:id, :t, 'exam', "
                    ":label, 'ACTIVE', :owner, now())"
                ),
                {"id": catalog, "t": tenant, "label": label, "owner": owner},
            )
            c.execute(
                sa.text(
                    "INSERT INTO tenant_catalog_items (id, tenant_id, catalog_version_id, "
                    "external_id, title) VALUES (:id, :t, :c, 'EXAM-100', :title)"
                ),
                {"id": uuid.uuid4(), "t": tenant, "c": catalog, "title": ITEM_TITLE},
            )
    return {
        "api_engine": runtime(database, "test_api"),
        "worker": runtime(database, "test_worker"),
        "human": runtime(database, "test_human"),
        "owner": database,
    }


def _bindings(field="exam_objective_id", catalog=CATALOG_A):
    return [{"catalog_version_id": str(catalog), "field": field}]


def _payload(bindings=None):
    return {"version_id": str(ENRICH_VERSION), "bindings": bindings or _bindings()}


def _reply(*entries):
    return "Result: " + json.dumps(list(entries))


def _queue_and_claim(world, actor, payload=None):
    result = service.request_enrichment(
        world["api_engine"], actor, ENRICH_SPINE, payload or _payload()
    )
    job = queue.claim_next(world["worker"], owner="test-worker")
    assert job is not None and str(job.id) == result["job_id"]
    return result, job


def _row_values(world):
    with world["owner"].connect() as c:
        return [
            tuple(r)
            for r in c.execute(
                sa.text(
                    "SELECT row_order, exam_objective_id, foundation_standard_ref "
                    "FROM spine_rows WHERE spine_version_id = :v ORDER BY row_order"
                ),
                {"v": ENRICH_VERSION},
            ).all()
        ]


def _proposals(world):
    with world["owner"].connect() as c:
        return c.execute(
            sa.text(
                "SELECT agent_name, action, resource_type, resource_id, expected_revision, change "
                "FROM action_proposals ORDER BY created_at"
            )
        ).all()


def test_creator_and_admin_can_request_and_viewer_and_sme_cannot(world):
    engine = world["api_engine"]
    result = service.request_enrichment(
        engine, _actor(CREATOR, TENANT_A, "CREATOR"), ENRICH_SPINE, _payload()
    )
    assert result["status"] == "QUEUED"
    assert uuid.UUID(result["job_id"])
    service.request_enrichment(engine, _actor(ADMIN, TENANT_A, "ADMIN"), ENRICH_SPINE, _payload())
    for user, role in [(VIEWER, "VIEWER"), (SME, "SME_REVIEWER")]:
        with pytest.raises(CoreError) as raised:
            service.request_enrichment(
                engine, _actor(user, TENANT_A, role), ENRICH_SPINE, _payload()
            )
        assert raised.value.status_code == 403


def test_other_tenant_and_other_creator_are_refused(world):
    engine = world["api_engine"]
    with pytest.raises(CoreError) as raised:
        service.request_enrichment(
            engine, _actor(OTHER_CREATOR, TENANT_B, "CREATOR"), ENRICH_SPINE, _payload()
        )
    assert raised.value.status_code == 404
    with pytest.raises(CoreError) as raised:
        service.request_enrichment(
            engine,
            _actor(CREATOR, TENANT_A, "CREATOR"),
            ENRICH_SPINE,
            _payload(_bindings(catalog=CATALOG_B)),
        )
    assert raised.value.status_code == 404


def test_approved_or_published_versions_and_bad_fields_are_refused(world):
    engine = world["api_engine"]
    actor = _actor(CREATOR, TENANT_A, "CREATOR")
    with pytest.raises(CoreError) as raised:
        service.request_enrichment(
            engine,
            actor,
            PUBLISHED_SPINE,
            {"version_id": str(PUBLISHED_VERSION), "bindings": _bindings()},
        )
    assert raised.value.status_code == 409
    with pytest.raises(CoreError) as raised:
        service.request_enrichment(
            engine, actor, ENRICH_SPINE, _payload(_bindings(field="national_skill_statement"))
        )
    assert raised.value.status_code == 422


def test_worker_records_proposals_and_writes_no_spine_rows(world):
    before = _row_values(world)
    _, job = _queue_and_claim(world, _actor(CREATOR, TENANT_A, "CREATOR"))
    provider = FakeProvider(
        reply=_reply(
            {"row": 1, "field": "exam_objective_id", "ref": "EXAM-100", "confidence": 0.9},
            {"row": 1, "field": "exam_objective_id", "ref": "EXAM-999", "confidence": 0.9},
            {"row": 2, "field": "exam_objective_id", "ref": "EXAM-100", "confidence": 0.9},
        )
    )
    result = service.run_enrichment_job(world["worker"], job, provider)
    assert result == {"proposal_count": 1, "dropped_count": 2}
    assert provider.calls == 1
    assert _row_values(world) == before  # no direct write

    proposals = _proposals(world)
    assert len(proposals) == 1
    agent, action, rtype, rid, revision, change = proposals[0]
    assert (agent, action, rtype, rid, revision) == (
        "enrichment",
        "UPDATE_ROWS",
        "spine_version",
        str(ENRICH_VERSION),
        0,
    )
    assert change["set"] == {"exam_objective_id": "EXAM-100"}
    assert change["row_order"] == 1
    assert change["evidence"] == {"exam_objective_id": ITEM_TITLE}


def test_proposal_is_not_committed_without_human_approval(world):
    _, job = _queue_and_claim(world, _actor(CREATOR, TENANT_A, "CREATOR"))
    service.run_enrichment_job(
        world["worker"],
        job,
        FakeProvider(
            reply=_reply(
                {"row": 1, "field": "exam_objective_id", "ref": "EXAM-100", "confidence": 0.9}
            )
        ),
    )
    ((_, _, _, _, _, change),) = _proposals(world)
    applied = []
    with pytest.raises(GovernanceError) as raised:
        governance.commit_approved(
            world["worker"],
            tenant_id=TENANT_A,
            proposal_id=_proposal_id(world),
            current_revision=0,
            apply=lambda s, c: applied.append(c),
        )
    assert raised.value.code == "NOT_APPROVED"
    assert applied == []
    governance.approve(
        world["human"],
        tenant_id=TENANT_A,
        approver_id=HUMAN,
        proposal_id=_proposal_id(world),
        approved_change=change,
    )
    committed = governance.commit_approved(
        world["worker"],
        tenant_id=TENANT_A,
        proposal_id=_proposal_id(world),
        current_revision=0,
        apply=lambda s, c: applied.append(c),
    )
    assert committed == change and len(applied) == 1


def _proposal_id(world):
    with world["owner"].connect() as c:
        return c.execute(sa.text("SELECT id FROM action_proposals LIMIT 1")).scalar_one()


def test_agent_cannot_approve_or_update_spine_rows_directly(world):
    _, job = _queue_and_claim(world, _actor(CREATOR, TENANT_A, "CREATOR"))
    service.run_enrichment_job(
        world["worker"],
        job,
        FakeProvider(
            reply=_reply(
                {"row": 1, "field": "exam_objective_id", "ref": "EXAM-100", "confidence": 0.9}
            )
        ),
    )
    with pytest.raises(sa.exc.DBAPIError) as raised:
        with world["worker"].begin() as c:
            c.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT_A)})
            c.execute(
                sa.text("UPDATE spine_rows SET exam_objective_id = 'X' WHERE id = :id"),
                {"id": ROW_1},
            )
    assert "permission denied" in str(raised.value).lower() or "42501" in str(raised.value)


def test_verbatim_evidence_rule_drops_unsupported_excerpts():
    rows = [{"exam_objective_id": "", "foundation_standard_ref": ""}]
    candidates: list[Candidate] = [
        {"field": "exam_objective_id", "ref": "EXAM-100", "title": ITEM_TITLE}
    ]
    good = _reply(
        {
            "row": 1,
            "field": "exam_objective_id",
            "ref": "EXAM-100",
            "confidence": 0.8,
            "excerpt": "exam objective EXAM-100 applies",
        }
    )
    bad = _reply(
        {
            "row": 1,
            "field": "exam_objective_id",
            "ref": "EXAM-100",
            "confidence": 0.8,
            "excerpt": "a paraphrase the title never says",
        }
    )
    assignments, dropped = validate_entries(good, rows, candidates)
    assert len(assignments) == 1 and assignments[0]["excerpt"] == "exam objective EXAM-100 applies"
    assignments, dropped = validate_entries(bad, rows, candidates)
    assert assignments == []
    assert dropped == ["row 1 exam_objective_id excerpt is not verbatim in its source"]


def test_model_cannot_mint_refs_or_overwrite_or_low_confidence():
    rows = [{"exam_objective_id": "SET", "foundation_standard_ref": ""}, {"exam_objective_id": ""}]
    candidates: list[Candidate] = [
        {"field": "exam_objective_id", "ref": "EXAM-100", "title": ITEM_TITLE}
    ]
    reply = _reply(
        {"row": 1, "field": "exam_objective_id", "ref": "EXAM-100", "confidence": 0.9},
        {"row": 2, "field": "exam_objective_id", "ref": "MINTED-1", "confidence": 0.9},
        {"row": 2, "field": "exam_objective_id", "ref": "EXAM-100", "confidence": 0.2},
        {"row": 2, "field": "workplace_skill_code", "ref": "EXAM-100", "confidence": 0.9},
    )
    assignments, dropped = validate_entries(reply, rows, candidates)
    assert assignments == []
    assert len(dropped) == 4


def test_provider_failure_gives_fixed_error_without_provider_text(world):
    _, job = _queue_and_claim(world, _actor(CREATOR, TENANT_A, "CREATOR"))
    secret = "upstream said: key sk-live-SECRET-123"
    provider = FakeProvider(error=RuntimeError(secret))
    with pytest.raises(EnrichmentModelError) as raised:
        service.run_enrichment_job(world["worker"], job, provider)
    assert str(raised.value) == "enrichment model call failed"
    assert raised.value.__cause__ is None and raised.value.__suppress_context__
    assert secret not in repr(raised.value)
    assert _proposals(world) == []
    with pytest.raises(EnrichmentModelError):
        run_enrichment(provider, [{}], [{"field": "exam_objective_id", "ref": "x", "title": "y"}])


def test_requester_and_admin_can_read_job_others_cannot(world):
    engine = world["api_engine"]
    result = service.request_enrichment(
        engine, _actor(CREATOR, TENANT_A, "CREATOR"), ENRICH_SPINE, _payload()
    )
    job_id = uuid.UUID(result["job_id"])
    assert (
        service.read_enrichment_job(engine, _actor(CREATOR, TENANT_A, "CREATOR"), job_id)["status"]
        == "QUEUED"
    )
    assert service.read_enrichment_job(engine, _actor(ADMIN, TENANT_A, "ADMIN"), job_id)
    with pytest.raises(CoreError) as raised:
        service.read_enrichment_job(engine, _actor(OTHER_CREATOR, TENANT_B, "CREATOR"), job_id)
    assert raised.value.status_code == 404
    with pytest.raises(CoreError) as raised:
        service.read_enrichment_job(engine, _actor(SME, TENANT_A, "SME_REVIEWER"), job_id)
    assert raised.value.status_code == 404
