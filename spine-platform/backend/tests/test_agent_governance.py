"""Phase F slice 1: an agent cannot commit a change without a valid human approval (INV-3, INV-6).

Real PostgreSQL on a disposable cluster, synthetic data only. Agents write through the worker
role; approvals go through the human-approver role; commits go through commit_approved().
"""

import uuid

import pytest
import sqlalchemy as sa
from test_tenancy import runtime

from spine_platform.agents import governance
from spine_platform.agents.governance import GovernanceError
from spine_platform.agents.tools import AGENT_TOOLS, ProposeTool

TENANT_A = uuid.UUID("80000000-0000-4000-8000-00000000000a")
TENANT_B = uuid.UUID("80000000-0000-4000-8000-00000000000b")
HUMAN = uuid.UUID("81000000-0000-4000-8000-000000000001")
OUTSIDER = uuid.UUID("81000000-0000-4000-8000-000000000002")
CHANGE = {"set": {"national_skill_statement": "approved text"}, "row": 1}


@pytest.fixture
def world(database):
    with database.begin() as c:
        for tenant, slug in [(TENANT_A, "alpha"), (TENANT_B, "beta")]:
            c.execute(
                sa.text("INSERT INTO tenants (id, slug, name) VALUES (:id, :s, :s)"),
                {"id": tenant, "s": slug},
            )
        c.execute(
            sa.text(
                "INSERT INTO users (id, email, name, role, cognito_sub, is_active) VALUES "
                "(:id, 'human@local.invalid', 'Human', 'ADMIN', :sub, true)"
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
    return {
        "worker": runtime(database, "test_worker"),
        "human": runtime(database, "test_human"),
        "owner": database,
    }


def propose(world, **overrides):
    values = dict(
        tenant_id=TENANT_A,
        agent_name="generation",
        action="UPDATE_ROWS",
        resource_type="spine_version",
        resource_id="v1",
        expected_revision=0,
        change=CHANGE,
    )
    values.update(overrides)
    return governance.propose(world["worker"], **values)


def noop_apply(_session, _change):
    return None


def test_agent_proposal_is_recorded_but_changes_nothing(world):
    before = world["owner"].connect().execute(sa.text("SELECT count(*) FROM spine_rows")).scalar()
    ref = propose(world)
    with world["owner"].connect() as c:
        stored = c.execute(
            sa.text(
                "SELECT agent_name, action, proposal_hash FROM action_proposals WHERE id = :id"
            ),
            {"id": ref.id},
        ).one()
        approvals = c.execute(sa.text("SELECT count(*) FROM action_approvals")).scalar()
        after = c.execute(sa.text("SELECT count(*) FROM spine_rows")).scalar()
    assert (stored.agent_name, stored.action) == ("generation", "UPDATE_ROWS")
    assert stored.proposal_hash == ref.proposal_hash
    assert approvals == 0
    assert after == before


def test_commit_without_approval_is_refused_and_applies_nothing(world):
    ref = propose(world)
    calls = []
    with pytest.raises(GovernanceError) as raised:
        governance.commit_approved(
            world["worker"],
            tenant_id=TENANT_A,
            proposal_id=ref.id,
            current_revision=0,
            apply=lambda s, c: calls.append(c),
        )
    assert raised.value.code == "NOT_APPROVED"
    assert calls == []


def test_agent_role_cannot_write_an_approval_directly(world):
    ref = propose(world)
    with world["worker"].begin() as c:
        c.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT_A)})
        with pytest.raises(sa.exc.DBAPIError) as raised:
            c.execute(
                sa.text(
                    "INSERT INTO action_approvals (id, tenant_id, proposal_id, proposal_hash, "
                    "approved_by, actor_kind, approved_change) VALUES (:id, :t, :p, :h, :u, "
                    "'HUMAN', CAST(:change AS jsonb))"
                ),
                {
                    "id": uuid.uuid4(),
                    "t": TENANT_A,
                    "p": ref.id,
                    "h": ref.proposal_hash,
                    "u": HUMAN,
                    "change": '{"row":1,"set":{"national_skill_statement":"approved text"}}',
                },
            )
    assert "permission denied" in str(raised.value).lower() or "42501" in str(raised.value)


def test_human_approval_of_the_exact_change_enables_one_commit(world):
    ref = propose(world)
    governance.approve(
        world["human"],
        tenant_id=TENANT_A,
        approver_id=HUMAN,
        proposal_id=ref.id,
        approved_change=CHANGE,
    )
    applied = []
    change = governance.commit_approved(
        world["worker"],
        tenant_id=TENANT_A,
        proposal_id=ref.id,
        current_revision=0,
        apply=lambda s, c: applied.append(c),
    )
    assert change == CHANGE
    assert len(applied) == 1


def test_second_commit_of_the_same_proposal_is_refused(world):
    ref = propose(world)
    governance.approve(
        world["human"],
        tenant_id=TENANT_A,
        approver_id=HUMAN,
        proposal_id=ref.id,
        approved_change=CHANGE,
    )
    governance.commit_approved(
        world["worker"],
        tenant_id=TENANT_A,
        proposal_id=ref.id,
        current_revision=0,
        apply=noop_apply,
    )
    with pytest.raises(GovernanceError) as raised:
        governance.commit_approved(
            world["worker"],
            tenant_id=TENANT_A,
            proposal_id=ref.id,
            current_revision=0,
            apply=noop_apply,
        )
    assert raised.value.code == "ALREADY_EXECUTED"


def test_approval_of_a_different_change_is_refused(world):
    ref = propose(world)
    with pytest.raises(GovernanceError) as raised:
        governance.approve(
            world["human"],
            tenant_id=TENANT_A,
            approver_id=HUMAN,
            proposal_id=ref.id,
            approved_change={"set": {"national_skill_statement": "something else"}},
        )
    assert raised.value.code == "APPROVAL_MISMATCH"


def test_stale_content_revision_blocks_commit_after_approval(world):
    ref = propose(world, expected_revision=3)
    governance.approve(
        world["human"],
        tenant_id=TENANT_A,
        approver_id=HUMAN,
        proposal_id=ref.id,
        approved_change=CHANGE,
    )
    calls = []
    with pytest.raises(GovernanceError) as raised:
        governance.commit_approved(
            world["worker"],
            tenant_id=TENANT_A,
            proposal_id=ref.id,
            current_revision=4,
            apply=lambda s, c: calls.append(c),
        )
    assert raised.value.code == "REVISION_CONFLICT"
    assert calls == []


def test_failed_apply_rolls_back_the_execution_record(world):
    ref = propose(world)
    governance.approve(
        world["human"],
        tenant_id=TENANT_A,
        approver_id=HUMAN,
        proposal_id=ref.id,
        approved_change=CHANGE,
    )

    def broken(_session, _change):
        raise RuntimeError("apply failed")

    with pytest.raises(RuntimeError):
        governance.commit_approved(
            world["worker"],
            tenant_id=TENANT_A,
            proposal_id=ref.id,
            current_revision=0,
            apply=broken,
        )
    with world["owner"].connect() as c:
        executed = c.execute(
            sa.text("SELECT count(*) FROM audit_events WHERE entity_id = :id"),
            {"id": str(ref.id)},
        ).scalar()
    assert executed == 0


def test_proposal_and_approval_are_immutable(world):
    ref = propose(world)
    governance.approve(
        world["human"],
        tenant_id=TENANT_A,
        approver_id=HUMAN,
        proposal_id=ref.id,
        approved_change=CHANGE,
    )
    with world["owner"].begin() as c:
        with pytest.raises(sa.exc.DBAPIError):
            c.execute(
                sa.text("UPDATE action_proposals SET change = '{}'::jsonb WHERE id = :id"),
                {"id": ref.id},
            )
    with world["owner"].begin() as c:
        with pytest.raises(sa.exc.DBAPIError):
            c.execute(
                sa.text("DELETE FROM action_approvals WHERE proposal_id = :id"), {"id": ref.id}
            )


def test_other_tenant_cannot_approve_or_commit_the_proposal(world):
    ref = propose(world)
    with pytest.raises(GovernanceError):
        governance.approve(
            world["human"],
            tenant_id=TENANT_B,
            approver_id=OUTSIDER,
            proposal_id=ref.id,
            approved_change=CHANGE,
        )
    with pytest.raises(GovernanceError) as raised:
        governance.commit_approved(
            world["worker"],
            tenant_id=TENANT_B,
            proposal_id=ref.id,
            current_revision=0,
            apply=noop_apply,
        )
    assert raised.value.code == "NOT_FOUND"


def test_unknown_action_and_negative_revision_are_rejected_before_writing(world):
    with pytest.raises(GovernanceError):
        propose(world, action="PUBLISH_EVERYTHING")
    with pytest.raises(GovernanceError):
        propose(world, expected_revision=-1)


def test_agents_get_only_propose_tools_and_no_engine_credentials(world):
    assert AGENT_TOOLS == ("propose_change",)
    tool = ProposeTool(world["worker"], TENANT_A, "generation")
    forbidden = {"approve", "commit", "publish", "mint_id", "mint"}
    assert not forbidden & set(AGENT_TOOLS)
    assert not any(hasattr(tool, name) for name in forbidden)
    ref = tool(
        action="UPDATE_ROWS",
        resource_type="spine_version",
        resource_id="v9",
        expected_revision=0,
        change=CHANGE,
    )
    assert isinstance(ref.id, uuid.UUID)
