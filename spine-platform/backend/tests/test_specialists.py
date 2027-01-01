"""Phase F specialists under the supervisor: read-only review and evidence, candidate-only USMO
proposals, tenant isolation, and the refusal to apply a NORMALIZE_USMO proposal.

Real PostgreSQL on a disposable cluster. Fixtures are reused from test_agent_platform.py and
test_enrichment.py.
"""

import json

import pytest
import sqlalchemy as sa
from test_agent_platform import _count, _seed_approved_concept  # noqa: F401 - fixtures/helpers
from test_enrichment import ENRICH_VERSION, HUMAN, TENANT_A, TENANT_B, FakeProvider, world  # noqa: F401
from test_spine_core_api import CREATOR, api  # noqa: F401 - api fixture

from spine_platform.agents import alignment, apply, governance, specialists
from spine_platform.agents import task_supervisor as supervisor
from spine_platform.agents.checkpoints import TenantCheckpointSaver
from spine_platform.spines.core import CoreActor, CoreError


def _usmo_id(world):  # noqa: F811
    with world["owner"].connect() as c:
        return str(c.execute(sa.text("SELECT id FROM usmo_entries LIMIT 1")).scalar_one())


def test_specialist_tool_surface_has_no_approve_commit_publish_or_mint():
    forbidden = ("approve", "commit", "publish", "mint", "decide", "apply")
    for name in (*specialists.TOOL_NAMES, *alignment.TOOL_NAMES):
        assert not any(word in name for word in forbidden), name


def test_unknown_task_is_refused_before_any_work(world):  # noqa: F811
    with pytest.raises(ValueError):
        supervisor.run_task(
            world["worker"],
            tenant_id=TENANT_A,
            version_id=ENRICH_VERSION,
            task="approve_everything",
            provider=FakeProvider(reply="[]"),
        )


def test_review_assistant_is_read_only(world):  # noqa: F811
    before_rows = _count(world, "spine_rows")
    before_props = _count(world, "action_proposals")
    result = supervisor.run_task(
        world["worker"],
        tenant_id=TENANT_A,
        version_id=ENRICH_VERSION,
        task="review",
        provider=FakeProvider(reply="[]"),
    )
    assert result["result"]["row_count"] == 2
    assert set(result["result"]) == {"row_count", "passed", "warnings"}
    assert _count(world, "spine_rows") == before_rows
    assert _count(world, "action_proposals") == before_props


def test_evidence_specialist_is_read_only_and_lists_links(world):  # noqa: F811
    result = supervisor.run_task(
        world["worker"],
        tenant_id=TENANT_A,
        version_id=ENRICH_VERSION,
        task="evidence",
        provider=FakeProvider(reply="[]"),
    )
    assert result["result"] == {"evidence_ids": []}


def test_another_tenant_sees_no_rows_in_review(world):  # noqa: F811
    result = supervisor.run_task(
        world["worker"],
        tenant_id=TENANT_B,
        version_id=ENRICH_VERSION,
        task="review",
        provider=FakeProvider(reply="[]"),
    )
    assert result["result"]["row_count"] == 0


def test_usmo_specialist_proposes_only_candidate_entries(world):  # noqa: F811
    _seed_approved_concept(world)
    entry = _usmo_id(world)
    provider = FakeProvider(
        reply=json.dumps(
            [
                {"usmo_entry_id": entry, "new_title": "Clear agent test entry"},
                {"usmo_entry_id": "00000000-0000-4000-8000-00000000dead", "new_title": "Invented"},
                {"usmo_entry_id": entry, "new_title": "Agent test entry"},  # same as current
            ]
        )
    )
    result = supervisor.run_task(
        world["worker"],
        tenant_id=TENANT_A,
        version_id=ENRICH_VERSION,
        task="usmo",
        provider=provider,
    )
    assert result["result"]["status"] == "PROPOSED"
    assert len(result["result"]["proposal_ids"]) == 1
    assert result["result"]["dropped"] == 2
    with world["owner"].connect() as c:
        action, change = c.execute(
            sa.text(
                "SELECT action, change FROM action_proposals "
                "WHERE agent_name = 'usmo_normalization'"
            )
        ).one()
    assert action == "NORMALIZE_USMO"
    assert change == {
        "usmo_entry_id": entry,
        "field": "title",
        "new_title": "Clear agent test entry",
    }


def test_normalisation_cannot_be_applied_in_this_slice(world):  # noqa: F811
    _seed_approved_concept(world)
    entry = _usmo_id(world)
    supervisor.run_task(
        world["worker"],
        tenant_id=TENANT_A,
        version_id=ENRICH_VERSION,
        task="usmo",
        provider=FakeProvider(reply=json.dumps([{"usmo_entry_id": entry, "new_title": "New"}])),
    )
    with world["owner"].connect() as c:
        proposal_id = c.execute(
            sa.text("SELECT id FROM action_proposals WHERE agent_name = 'usmo_normalization'")
        ).scalar_one()
    governance.approve(
        world["human"],
        tenant_id=TENANT_A,
        approver_id=HUMAN,
        proposal_id=proposal_id,
        approved_change={"usmo_entry_id": entry, "field": "title", "new_title": "New"},
    )
    with pytest.raises(CoreError) as raised:
        apply.apply_approved(
            world["api_engine"],
            world["human"],
            CoreActor(CREATOR, TENANT_A, "CREATOR"),
            proposal_id,
        )
    assert (raised.value.status_code, raised.value.code) == (409, "NOT_APPLICABLE")


def test_supervisor_threads_resume_only_inside_their_tenant(world):  # noqa: F811
    result = supervisor.run_task(
        world["worker"],
        tenant_id=TENANT_A,
        version_id=ENRICH_VERSION,
        task="review",
        provider=FakeProvider(reply="[]"),
    )
    config = {"configurable": {"thread_id": result["thread_id"]}}
    own = TenantCheckpointSaver(world["worker"], tenant_id=TENANT_A, actor_id=None)
    other = TenantCheckpointSaver(world["worker"], tenant_id=TENANT_B, actor_id=None)
    assert own.get_tuple(config) is not None
    assert other.get_tuple(config) is None
