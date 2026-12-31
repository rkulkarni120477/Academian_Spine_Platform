"""LangGraph supervisor (Phase F slice 2): routing, proposals only, no approve or commit path.

Real PostgreSQL on a disposable cluster, synthetic data only.
"""

import uuid

import pytest
import sqlalchemy as sa
from test_tenancy import runtime

from spine_platform.agents import governance
from spine_platform.agents.governance import GovernanceError
from spine_platform.agents.supervisor import SPECIALIST_ACTIONS, SPECIALISTS, build_supervisor
from spine_platform.agents.tools import ProposeTool

TENANT = uuid.UUID("a0000000-0000-4000-8000-00000000000a")
CHANGE = {"set": {"national_skill_statement": "drafted by specialist"}}


@pytest.fixture
def world(database):
    with database.begin() as c:
        c.execute(
            sa.text("INSERT INTO tenants (id, slug, name) VALUES (:id, 'alpha', 'Alpha')"),
            {"id": TENANT},
        )
    return runtime(database, "test_worker")


def graph_for(engine):
    tools = {name: ProposeTool(engine, TENANT, name) for name in SPECIALISTS}
    return build_supervisor(tools)


def run(graph, **state):
    return graph.invoke({"resource_type": "spine_version", "resource_id": "v1", **state})


def count_proposals(database):
    # Owner connection: a role without tenant context would see zero rows.
    with database.connect() as c:
        return c.execute(sa.text("SELECT count(*) FROM action_proposals")).scalar()


def test_graph_has_no_approve_commit_publish_or_id_nodes():
    names = set(build_supervisor({n: _Stub() for n in SPECIALISTS}).get_graph().nodes)
    forbidden = {"approve", "commit", "publish", "mint_id", "apply"}
    assert not (names & forbidden)
    assert set(SPECIALISTS) <= names


class _Stub:
    def __call__(self, **kwargs):  # pragma: no cover - never called in the structure test
        raise AssertionError("not expected")


def test_missing_specialist_tool_is_refused_at_build_time(world):
    with pytest.raises(ValueError):
        build_supervisor({"generation": ProposeTool(world, TENANT, "generation")})


@pytest.mark.parametrize("specialist", SPECIALISTS)
def test_each_specialist_proposes_only_its_own_action(world, database, specialist):
    graph = graph_for(world)
    result = run(graph, task=specialist, change=CHANGE)
    assert "error" not in result
    # Read as the owner: forced RLS hides the row from a role with no tenant context.
    with database.connect() as c:
        row = c.execute(
            sa.text("SELECT agent_name, action FROM action_proposals WHERE id = :id"),
            {"id": uuid.UUID(result["proposal_id"])},
        ).one()
    assert row.agent_name == specialist
    assert row.action == SPECIALIST_ACTIONS[specialist]


def test_unknown_task_routes_nowhere_and_writes_nothing(world, database):
    before = count_proposals(database)
    result = run(graph_for(world), task="publish_everything", change=CHANGE)
    assert result["error"] == "unknown task"
    assert "proposal_id" not in result
    assert count_proposals(database) == before


def test_specialist_without_a_change_writes_nothing(world, database):
    before = count_proposals(database)
    result = run(graph_for(world), task="generation")
    assert result["error"] == "a change is required"
    assert count_proposals(database) == before


def test_graph_proposal_cannot_commit_without_a_human_approval(world):
    result = run(graph_for(world), task="review_assistant", change=CHANGE)
    calls = []
    with pytest.raises(GovernanceError) as raised:
        governance.commit_approved(
            world,
            tenant_id=TENANT,
            proposal_id=uuid.UUID(result["proposal_id"]),
            current_revision=0,
            apply=lambda s, c: calls.append(c),
        )
    assert raised.value.code == "NOT_APPROVED"
    assert calls == []
