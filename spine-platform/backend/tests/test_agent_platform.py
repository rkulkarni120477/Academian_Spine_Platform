"""Phase F: supervised alignment agent, tenant-safe checkpoints, and the approval boundary.

Real PostgreSQL on a disposable cluster. The fixture world is reused from test_enrichment.py.
"""

import json
import uuid

import pytest
import sqlalchemy as sa
from test_enrichment import (  # noqa: F401 - world is a fixture
    CATALOG_B,
    CREATOR,
    ENRICH_VERSION,
    HUMAN,
    ROW_1,
    TENANT_A,
    TENANT_B,
    FakeProvider,
    _reply,
    world,
)
from test_spine_core_api import api  # noqa: F401 - api is a fixture

from spine_platform.agents import alignment, governance
from spine_platform.agents.checkpoints import TenantCheckpointSaver
from spine_platform.agents.governance import GovernanceError
from spine_platform.generation.pipeline import ProviderNotConfigured, UnconfiguredProvider

CONCEPT = uuid.UUID("73000000-0000-4000-8000-0000000000c1")
USMO = uuid.UUID("73000000-0000-4000-8000-0000000000a1")


def _seed_approved_concept(world):  # noqa: F811
    with world["owner"].begin() as c:
        c.execute(sa.text("SET LOCAL session_replication_role = replica"))
        c.execute(
            sa.text(
                "INSERT INTO usmo_entries (id, tenant_id, usmo_id, title, created_by) "
                "VALUES (:id, :t, 'USMO-AGENT-1', 'Agent test entry', :creator)"
            ),
            {"id": USMO, "t": TENANT_A, "creator": CREATOR},
        )
        c.execute(
            sa.text(
                "INSERT INTO concepts (id, tenant_id, spine_row_id, usmo_entry_id, label, status, "
                "created_by, decided_by, decided_at) VALUES (:id, :t, :row, :usmo, "
                "'Agent concept', "
                "'APPROVED', :creator, :human, now())"
            ),
            {
                "id": CONCEPT,
                "t": TENANT_A,
                "row": ROW_1,
                "usmo": USMO,
                "creator": CREATOR,
                "human": HUMAN,
            },
        )


def _item_ids(world):  # noqa: F811
    with world["owner"].connect() as c:
        rows = c.execute(
            sa.text(
                "SELECT i.tenant_id, i.id FROM tenant_catalog_items i "
                "JOIN tenant_catalog_versions v ON v.id = i.catalog_version_id"
            )
        ).all()
    return {str(t): str(i) for t, i in rows}


def _count(world, table):  # noqa: F811
    with world["owner"].connect() as c:
        return c.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar_one()


def _proposal(world):  # noqa: F811
    with world["owner"].connect() as c:
        return c.execute(
            sa.text(
                "SELECT id, change FROM action_proposals WHERE agent_name = 'alignment' "
                "ORDER BY created_at LIMIT 1"
            )
        ).one()


def test_tool_surface_has_no_approve_commit_publish_or_mint():
    """The agent's tools cannot approve, commit, publish, or mint identifiers."""
    forbidden = ("approve", "commit", "publish", "mint", "decide", "apply")
    assert alignment.TOOL_NAMES
    for name in alignment.TOOL_NAMES:
        assert not any(word in name for word in forbidden), name


def test_agent_proposes_only_candidate_ids_and_writes_no_alignments(world):  # noqa: F811
    _seed_approved_concept(world)
    item_a = _item_ids(world)[str(TENANT_A)]
    item_b = _item_ids(world)[str(TENANT_B)]
    provider = FakeProvider(
        reply=json.dumps(
            [
                {
                    "concept_id": str(CONCEPT),
                    "catalog_item_id": item_a,
                    "alignment_type": "ALIGNED_TO",
                    "rationale": "same objective",
                },
                {
                    "concept_id": str(uuid.uuid4()),
                    "catalog_item_id": item_a,
                    "alignment_type": "ALIGNED_TO",
                    "rationale": "invented concept",
                },
                {
                    "concept_id": str(CONCEPT),
                    "catalog_item_id": item_b,
                    "alignment_type": "ALIGNED_TO",
                    "rationale": "other tenant's item",
                },
            ]
        )
    )
    before = _count(world, "alignments")

    result = alignment.run_alignment(
        world["worker"], tenant_id=TENANT_A, version_id=ENRICH_VERSION, provider=provider
    )

    assert result["status"] == "PROPOSED"
    assert len(result["proposal_ids"]) == 1 and result["dropped"] == 2
    assert _count(world, "alignments") == before  # nothing committed
    _, change = _proposal(world)
    assert change["catalog_item_id"] == item_a and change["concept_id"] == str(CONCEPT)


def test_no_candidates_means_no_model_call(world):  # noqa: F811
    provider = FakeProvider(reply="[]")
    result = alignment.run_alignment(
        world["worker"], tenant_id=TENANT_A, version_id=ENRICH_VERSION, provider=provider
    )
    assert result["status"] == "NO_CANDIDATES"
    assert provider.calls == 0


def test_unconfigured_provider_fails_closed(world):  # noqa: F811
    _seed_approved_concept(world)
    with pytest.raises(ProviderNotConfigured):
        alignment.run_alignment(
            world["worker"],
            tenant_id=TENANT_A,
            version_id=ENRICH_VERSION,
            provider=UnconfiguredProvider(),
        )
    assert _count(world, "action_proposals") == 0


def test_commit_requires_a_human_approval_and_is_one_time(world):  # noqa: F811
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
    proposal_id, change = _proposal(world)
    applied = []

    with pytest.raises(GovernanceError) as raised:
        governance.commit_approved(
            world["worker"],
            tenant_id=TENANT_A,
            proposal_id=proposal_id,
            current_revision=0,
            apply=lambda s, c: applied.append(c),
        )
    assert raised.value.code == "NOT_APPROVED" and applied == []

    governance.approve(
        world["human"],
        tenant_id=TENANT_A,
        approver_id=HUMAN,
        proposal_id=proposal_id,
        approved_change=change,
    )
    governance.commit_approved(
        world["worker"],
        tenant_id=TENANT_A,
        proposal_id=proposal_id,
        current_revision=0,
        apply=lambda s, c: applied.append(c),
    )
    assert len(applied) == 1

    with pytest.raises(GovernanceError) as reused:
        governance.commit_approved(
            world["worker"],
            tenant_id=TENANT_A,
            proposal_id=proposal_id,
            current_revision=0,
            apply=lambda s, c: applied.append(c),
        )
    assert reused.value.code == "ALREADY_EXECUTED" and len(applied) == 1


def test_changed_approval_and_other_tenant_are_refused(world):  # noqa: F811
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
    proposal_id, change = _proposal(world)
    altered = {**change, "alignment_type": "EQUIVALENT_TO"}
    with pytest.raises(GovernanceError) as stale:
        governance.approve(
            world["human"],
            tenant_id=TENANT_A,
            approver_id=HUMAN,
            proposal_id=proposal_id,
            approved_change=altered,
        )
    assert (stale.value.status_code, stale.value.code) == (409, "APPROVAL_MISMATCH")

    with pytest.raises(GovernanceError) as other:
        governance.commit_approved(
            world["worker"],
            tenant_id=TENANT_B,
            proposal_id=proposal_id,
            current_revision=0,
            apply=lambda s, c: None,
        )
    assert other.value.status_code == 404


def test_checkpoints_resume_only_inside_their_tenant(world):  # noqa: F811
    _seed_approved_concept(world)
    result = alignment.run_alignment(
        world["worker"],
        tenant_id=TENANT_A,
        version_id=ENRICH_VERSION,
        provider=FakeProvider(reply="[]"),
    )
    thread = result["thread_id"]
    own = TenantCheckpointSaver(world["worker"], tenant_id=TENANT_A, actor_id=None)
    other = TenantCheckpointSaver(world["worker"], tenant_id=TENANT_B, actor_id=None)
    config = {"configurable": {"thread_id": thread}}

    latest = own.get_tuple(config)
    assert latest is not None
    assert len(list(own.list(config))) >= 1
    assert other.get_tuple(config) is None
    assert list(other.list(config)) == []
    assert _count(world, "agent_checkpoints") >= 1


def test_checkpoint_rows_cannot_be_altered_by_the_worker(world):  # noqa: F811
    _seed_approved_concept(world)
    alignment.run_alignment(
        world["worker"],
        tenant_id=TENANT_A,
        version_id=ENRICH_VERSION,
        provider=FakeProvider(reply="[]"),
    )
    with pytest.raises(sa.exc.DBAPIError) as raised, world["worker"].begin() as c:
        c.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT_A)})
        c.execute(sa.text("UPDATE agent_checkpoints SET metadata_blob = '\\x00'::bytea"))
    assert (
        "permission denied" in str(raised.value).lower()
        or "append-only" in str(raised.value).lower()
        or "historical" in str(raised.value).lower()
    )
