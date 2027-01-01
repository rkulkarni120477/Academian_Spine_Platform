"""Approved ALIGN_CATALOGUE proposals become APPROVED alignments only through a human apply.

Real PostgreSQL on a disposable cluster. Fixtures are reused from test_agent_platform.py and
test_enrichment.py.
"""

import json
import uuid

import pytest
import sqlalchemy as sa
from test_agent_platform import (  # noqa: F401 - fixtures and helpers
    CONCEPT,
    _count,
    _item_ids,
    _proposal,
    _seed_approved_concept,
)
from test_enrichment import (  # noqa: F401 - world is a fixture
    ENRICH_VERSION,
    HUMAN,
    TENANT_A,
    TENANT_B,
    FakeProvider,
    world,
)
from test_spine_core_api import CREATOR, OTHER_CREATOR, VIEWER, api  # noqa: F401 - api fixture

from spine_platform.agents import alignment, apply, governance
from spine_platform.spines.core import CoreActor, CoreError


def _actor(user, tenant, role):
    return CoreActor(user_id=user, tenant_id=tenant, role=role)


def _propose_and_approve(world):  # noqa: F811
    _seed_approved_concept(world)
    item_a = _item_ids(world)[str(TENANT_A)]
    alignment.run_alignment(
        world["worker"],
        tenant_id=TENANT_A,
        version_id=ENRICH_VERSION,
        provider=FakeProvider(
            reply=json.dumps(
                [
                    {
                        "concept_id": str(CONCEPT),
                        "catalog_item_id": item_a,
                        "alignment_type": "ALIGNED_TO",
                        "rationale": "same objective",
                    }
                ]
            )
        ),
    )
    proposal_id, change = _proposal(world)
    governance.approve(
        world["human"],
        tenant_id=TENANT_A,
        approver_id=HUMAN,
        proposal_id=proposal_id,
        approved_change=change,
    )
    return proposal_id, change


def _alignments(world):  # noqa: F811
    with world["owner"].connect() as c:
        return c.execute(
            sa.text(
                "SELECT status, origin, created_by, decided_by, alignment_type, rationale "
                "FROM alignments"
            )
        ).all()


def test_approved_proposal_is_finalised_with_the_applying_human_as_decider(world):  # noqa: F811
    proposal_id, _ = _propose_and_approve(world)
    result = apply.apply_approved(
        world["api_engine"], world["human"], _actor(CREATOR, TENANT_A, "CREATOR"), proposal_id
    )
    assert result["status"] == "APPLIED"
    ((status, origin, created_by, decided_by, alignment_type, rationale),) = _alignments(world)
    assert (status, origin, alignment_type) == ("APPROVED", "MANUAL", "ALIGNED_TO")
    assert created_by == decided_by == CREATOR
    assert rationale == "same objective"


def test_apply_without_human_approval_is_refused(world):  # noqa: F811
    _seed_approved_concept(world)
    item_a = _item_ids(world)[str(TENANT_A)]
    alignment.run_alignment(
        world["worker"],
        tenant_id=TENANT_A,
        version_id=ENRICH_VERSION,
        provider=FakeProvider(
            reply=json.dumps(
                [
                    {
                        "concept_id": str(CONCEPT),
                        "catalog_item_id": item_a,
                        "alignment_type": "ALIGNED_TO",
                        "rationale": "x",
                    }
                ]
            )
        ),
    )
    proposal_id, _ = _proposal(world)
    with pytest.raises(CoreError) as raised:
        apply.apply_approved(
            world["api_engine"], world["human"], _actor(CREATOR, TENANT_A, "CREATOR"), proposal_id
        )
    assert (raised.value.status_code, raised.value.code) == (409, "NOT_APPROVED")
    assert _alignments(world) == []


def test_an_approved_proposal_is_applied_exactly_once(world):  # noqa: F811
    proposal_id, _ = _propose_and_approve(world)
    actor = _actor(CREATOR, TENANT_A, "CREATOR")
    apply.apply_approved(world["api_engine"], world["human"], actor, proposal_id)
    with pytest.raises(CoreError) as raised:
        apply.apply_approved(world["api_engine"], world["human"], actor, proposal_id)
    assert raised.value.code == "ALREADY_EXECUTED"
    assert len(_alignments(world)) == 1


def test_viewer_and_other_tenant_cannot_apply(world):  # noqa: F811
    proposal_id, _ = _propose_and_approve(world)
    with pytest.raises(CoreError) as viewer:
        apply.apply_approved(
            world["api_engine"], world["human"], _actor(VIEWER, TENANT_A, "VIEWER"), proposal_id
        )
    assert viewer.value.status_code == 403
    with pytest.raises(CoreError) as other:
        apply.apply_approved(
            world["api_engine"],
            world["human"],
            _actor(OTHER_CREATOR, TENANT_B, "CREATOR"),
            proposal_id,
        )
    assert other.value.status_code == 404
    assert _alignments(world) == []


def test_a_direct_approved_insert_outside_an_apply_is_refused(world):  # noqa: F811
    _seed_approved_concept(world)
    item_a = _item_ids(world)[str(TENANT_A)]
    with pytest.raises(sa.exc.DBAPIError) as raised, world["human"].begin() as c:
        c.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT_A)})
        c.execute(sa.text("SELECT set_config('app.actor_id', :u, true)"), {"u": str(HUMAN)})
        c.execute(
            sa.text(
                "INSERT INTO alignments (id, tenant_id, concept_id, catalog_item_id, "
                "alignment_type, origin, status, created_by, decided_by, decided_at) VALUES "
                "(:id, :t, :concept, :item, 'ALIGNED_TO', 'MANUAL', 'APPROVED', :u, :u, now())"
            ),
            {"id": uuid.uuid4(), "t": TENANT_A, "concept": CONCEPT, "item": item_a, "u": HUMAN},
        )
    assert "always created PROPOSED" in str(raised.value)
    assert _alignments(world) == []


def test_an_apply_cannot_insert_a_different_alignment_than_approved(world):  # noqa: F811
    proposal_id, _ = _propose_and_approve(world)
    item_a = _item_ids(world)[str(TENANT_A)]
    with pytest.raises(sa.exc.DBAPIError) as raised, world["human"].begin() as c:
        c.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT_A)})
        c.execute(sa.text("SELECT set_config('app.actor_id', :u, true)"), {"u": str(HUMAN)})
        c.execute(
            sa.text("SELECT set_config('app.apply_proposal_id', :p, true)"), {"p": str(proposal_id)}
        )
        c.execute(
            sa.text(
                "INSERT INTO alignments (id, tenant_id, concept_id, catalog_item_id, "
                "alignment_type, origin, status, created_by, decided_by, decided_at) VALUES "
                "(:id, :t, :concept, :item, 'EQUIVALENT_TO', 'MANUAL', 'APPROVED', :u, :u, now())"
            ),
            {"id": uuid.uuid4(), "t": TENANT_A, "concept": CONCEPT, "item": item_a, "u": HUMAN},
        )
    assert "No human approval covers" in str(raised.value)


def test_the_worker_cannot_write_alignments_at_all(world):  # noqa: F811
    _seed_approved_concept(world)
    item_a = _item_ids(world)[str(TENANT_A)]
    with pytest.raises(sa.exc.DBAPIError) as raised, world["worker"].begin() as c:
        c.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT_A)})
        c.execute(
            sa.text(
                "INSERT INTO alignments (id, tenant_id, concept_id, catalog_item_id, "
                "alignment_type, origin, status, created_by, decided_by, decided_at) VALUES "
                "(:id, :t, :concept, :item, 'ALIGNED_TO', 'MANUAL', 'APPROVED', :u, :u, now())"
            ),
            {"id": uuid.uuid4(), "t": TENANT_A, "concept": CONCEPT, "item": item_a, "u": CREATOR},
        )
    assert "permission denied" in str(raised.value).lower()
    assert _count(world, "alignments") == 0
