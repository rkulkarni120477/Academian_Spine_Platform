"""Human-approved enrichment apply: only an approved change reaches spine_rows (INV-3, INV-6).

Real PostgreSQL on a disposable cluster. The enrichment fixture world is reused from
test_enrichment.py.
"""

import pytest
import sqlalchemy as sa
from test_enrichment import (  # noqa: F401 - world is a fixture
    HUMAN,
    ROW_1,
    ROW_2,
    FakeProvider,
    _proposal_id,
    _queue_and_claim,
    _reply,
    _row_values,
    world,
)
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    OTHER_CREATOR,
    TENANT_A,
    TENANT_B,
    VIEWER,
    api,
)

from spine_platform.agents import governance
from spine_platform.enrichment import apply as enrichment_apply
from spine_platform.enrichment import service
from spine_platform.spines.core import CoreActor, CoreError


def _actor(user, tenant, role):
    return CoreActor(user_id=user, tenant_id=tenant, role=role)


def _propose_row_one(world):  # noqa: F811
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
    ((_, _, _, _, _, change),) = (
        world["owner"]
        .connect()
        .execute(
            sa.text(
                "SELECT agent_name, action, resource_type, resource_id, expected_revision, change "
                "FROM action_proposals"
            )
        )
        .all()
    )
    return _proposal_id(world), change


def _approve(world, proposal_id, change):  # noqa: F811
    governance.approve(
        world["human"],
        tenant_id=TENANT_A,
        approver_id=HUMAN,
        proposal_id=proposal_id,
        approved_change=change,
    )


def _apply(world, actor, proposal_id):  # noqa: F811
    return enrichment_apply.apply_enrichment(
        world["api_engine"], world["human"], actor, proposal_id
    )


def test_approved_change_is_applied_to_the_named_row_only(world):  # noqa: F811
    before = _row_values(world)
    proposal_id, change = _propose_row_one(world)
    _approve(world, proposal_id, change)

    result = _apply(world, _actor(CREATOR, TENANT_A, "CREATOR"), proposal_id)

    assert result == {"proposal_id": str(proposal_id), "status": "APPLIED", "row_id": str(ROW_1)}
    after = _row_values(world)
    assert after[0] == (1, "EXAM-100", "")  # the named row changed
    assert after[1:] == before[1:]  # the other row did not


def test_apply_without_human_approval_is_refused(world):  # noqa: F811
    before = _row_values(world)
    proposal_id, _ = _propose_row_one(world)

    with pytest.raises(CoreError) as raised:
        _apply(world, _actor(CREATOR, TENANT_A, "CREATOR"), proposal_id)

    assert (raised.value.status_code, raised.value.code) == (409, "NOT_APPROVED")
    assert _row_values(world) == before


def test_an_approved_change_is_applied_exactly_once(world):  # noqa: F811
    proposal_id, change = _propose_row_one(world)
    _approve(world, proposal_id, change)
    actor = _actor(CREATOR, TENANT_A, "CREATOR")
    _apply(world, actor, proposal_id)

    with pytest.raises(CoreError) as raised:
        _apply(world, actor, proposal_id)

    assert raised.value.code == "ALREADY_EXECUTED"


def test_viewer_and_other_tenant_cannot_apply(world):  # noqa: F811
    proposal_id, change = _propose_row_one(world)
    _approve(world, proposal_id, change)

    with pytest.raises(CoreError) as viewer:
        _apply(world, _actor(VIEWER, TENANT_A, "VIEWER"), proposal_id)
    assert viewer.value.status_code == 403

    with pytest.raises(CoreError) as other:
        _apply(world, _actor(OTHER_CREATOR, TENANT_B, "CREATOR"), proposal_id)
    assert other.value.status_code == 404


def test_direct_reference_write_without_an_approved_proposal_is_refused(world):  # noqa: F811
    with pytest.raises(sa.exc.DBAPIError) as raised:
        with world["human"].begin() as c:
            c.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT_A)})
            c.execute(
                sa.text("UPDATE spine_rows SET exam_objective_id = 'X' WHERE id = :id"),
                {"id": ROW_2},
            )
    assert "change only through an approved proposal" in str(raised.value)


def test_approved_proposal_cannot_change_fields_other_than_reference_fields(world):  # noqa: F811
    proposal_id, change = _propose_row_one(world)
    _approve(world, proposal_id, change)
    with pytest.raises(sa.exc.DBAPIError) as raised:
        with world["human"].begin() as c:
            c.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT_A)})
            c.execute(
                sa.text("SELECT set_config('app.apply_proposal_id', :p, true)"),
                {"p": str(proposal_id)},
            )
            c.execute(
                sa.text("UPDATE spine_rows SET course_id_national = 'HACKED' WHERE id = :id"),
                {"id": ROW_1},
            )
    # Column privilege refuses first; the guard is the second line of defence.
    assert "permission denied" in str(raised.value) or "Only reference fields" in str(raised.value)
