"""MCP K-12 fields: the read shape, the reference merge rules on writes, and approved apply.

Real PostgreSQL. Rows are seeded as the schema owner with the replica-role bypass (test seed only:
the owner inherits the approver role, and the approver guard would refuse the seed).
"""

# ruff: noqa: F811 - pytest fixtures are reused by name from the update-rows module.
import json
import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_mcp_reads import _call
from test_mcp_update_rows import (  # noqa: F401 - world is a fixture
    ADMIN,
    _payload,
    _post,
    _revision,
    _row_ids,
    world,
)
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    DRAFT_SPINE,
    DRAFT_VERSION,
    TENANT_A,
    api,
    headers,
)
from test_tenancy import runtime

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.k12.rows import K12_FIELD_KEYS
from spine_platform.main import create_app

KEY = K12_FIELD_KEYS[0]


def _seed(engine, row_id, k12, certificates, usmo):
    with engine.begin() as c:
        c.execute(sa.text("SET LOCAL session_replication_role = replica"))
        c.execute(
            sa.text(
                "UPDATE spine_rows SET k12_fields = CAST(:k AS jsonb), "
                "certificates = CAST(:c AS jsonb), usmo_objectives = CAST(:u AS jsonb) "
                "WHERE id = :id"
            ),
            {
                "k": json.dumps(k12),
                "c": json.dumps(certificates),
                "u": json.dumps(usmo) if usmo is not None else None,
                "id": uuid.UUID(row_id),
            },
        )


def _stored(engine, row_id):
    with engine.connect() as c:
        return c.execute(
            sa.text(
                "SELECT k12_fields, certificates, usmo_objectives FROM spine_rows WHERE id = :id"
            ),
            {"id": uuid.UUID(row_id)},
        ).one()


def _k12_payload(row_id, k12=None, usmo=None):
    row = _payload(row_id)
    if k12 is not None:
        row["k12_fields"] = k12
    if usmo is not None:
        row["usmo_objectives"] = usmo
    return row


def _propose(client, rows, user=CREATOR):
    return _call(
        client,
        user,
        TENANT_A,
        "update_rows",
        {"spine_id": str(DRAFT_SPINE), "expected_revision": _revision(client), "rows": rows},
    )


def test_get_rows_returns_flattened_k12_without_server_provenance(world):
    row_id = _row_ids(world)[0]
    _seed(
        world,
        row_id,
        {"source_evidence": "server copy", KEY: "stored", "cert__nccer_relationship": "required"},
        {"nccer": {"id": "N-1", "text": "NCCER", "uri": ""}},
        ["U-1"],
    )
    with TestClient(create_app()) as client:
        loaded = _call(
            client,
            CREATOR,
            TENANT_A,
            "get_rows",
            {"spine_id": str(DRAFT_SPINE), "row_ids": [row_id]},
        )
    row = loaded["rows"][0]
    assert row["k12_fields"][KEY] == "stored"
    assert row["k12_fields"]["cert__nccer_id"] == "N-1"
    assert row["k12_fields"]["cert__nccer_text"] == "NCCER"
    assert row["k12_fields"]["cert__nccer_relationship"] == "required"
    assert "source_evidence" not in row["k12_fields"]
    assert row["usmo_objectives"] == ["U-1"]


def test_write_keeps_server_provenance_and_moves_certificate_values(world):
    row_id = _row_ids(world)[0]
    _seed(
        world,
        row_id,
        {"source_evidence": "server copy", "cert__nccer_relationship": "required"},
        {"nccer": {"id": "N-1", "text": "old", "uri": ""}},
        None,
    )
    with TestClient(create_app()) as client:
        proposal = _propose(
            client,
            [
                _k12_payload(
                    row_id,
                    k12={
                        "source_evidence": "forged",
                        KEY: "new",
                        "cert__nccer_id": "N-2",
                        "cert__nccer_text": "NCCER 2",
                    },
                    usmo=["U-2"],
                )
            ],
        )
        assert proposal["status"] == "PENDING_APPROVAL"
        change_row = proposal["change"]["rows"][0]
        assert change_row["k12_fields"]["source_evidence"] == "server copy"
        assert change_row["k12_fields"][KEY] == "new"
        assert change_row["k12_fields"]["cert__nccer_relationship"] == "required"
        assert change_row["certificates"] == {"nccer": {"id": "N-2", "text": "NCCER 2", "uri": ""}}
        assert change_row["usmo_objectives"] == ["U-2"]
        approved = client.post(
            f"/api/v1/approvals/{proposal['proposal_id']}/approve",
            headers=headers(ADMIN, TENANT_A),
            json={"change": proposal["change"]},
        )
        assert approved.status_code == 200, approved.text
        response = _post(client, ADMIN, f"/api/v1/approvals/{proposal['proposal_id']}/apply")
    assert response.status_code == 200, response.text
    k12, certificates, usmo = _stored(world, row_id)
    assert k12["source_evidence"] == "server copy"
    assert k12[KEY] == "new"
    assert certificates == {"nccer": {"id": "N-2", "text": "NCCER 2", "uri": ""}}
    assert usmo == ["U-2"]


def test_unknown_k12_field_is_refused(world):
    row_id = _row_ids(world)[0]
    with TestClient(create_app()) as client:
        result = _propose(client, [_k12_payload(row_id, k12={"not_a_field": "x"})])
    assert result["error"] == "VALIDATION_FAILED"
    assert "not_a_field" in result["message"]


def test_usmo_objectives_must_be_a_list_of_strings(world):
    row_id = _row_ids(world)[0]
    with TestClient(create_app()) as client:
        result = _propose(client, [_k12_payload(row_id, usmo="U-1")])
    assert result["error"] == "VALIDATION_FAILED"


def test_approver_role_cannot_write_k12_columns_outside_an_approved_apply(world):
    row_id = _row_ids(world)[0]
    engine = runtime(world, "test_human")
    try:
        with pytest.raises(sa.exc.DBAPIError) as raised:
            with (
                TenantSession(engine, scope=TenantContext(TENANT_A, ADMIN)) as session,
                session.begin(),
            ):
                session.execute(
                    sa.text(
                        "UPDATE spine_rows SET k12_fields = CAST('{}' AS jsonb) WHERE id = :id"
                    ),
                    {"id": uuid.UUID(row_id)},
                )
        assert "approved proposal" in str(raised.value)
    finally:
        engine.dispose()
