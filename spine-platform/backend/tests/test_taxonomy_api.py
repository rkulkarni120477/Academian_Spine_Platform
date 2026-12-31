"""Controlled-vocabulary nodes such as the K-12 subject list (Phase E, reference model)."""

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_reviews_api import ADMIN, _add_user
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    OTHER_CREATOR,
    SME,
    TENANT_A,
    TENANT_B,
    VIEWER,
    api,
    headers,
)
from test_tenancy import runtime

from spine_platform.main import create_app
from spine_platform.taxonomy.service import active_names

K12_CSV = (
    "code,name,is_active\nMATH,Mathematics,true\nART,Visual art,true\nOLD,Retired subject,false\n"
)


@pytest.fixture(autouse=True)
def _admin_member(api, database):  # noqa: F811 - api seeds the tenants and creator users
    _add_user(database, ADMIN, "admin@local.invalid", "ADMIN", TENANT_A)


def _import(client, user=ADMIN, tenant=TENANT_A, content=K12_CSV, taxonomy_type="K12_SUBJECT"):
    return client.post(
        "/api/v1/usmo/taxonomy/import",
        json={"taxonomy_type": taxonomy_type, "format": "csv", "content": content},
        headers=headers(user, tenant),
    )


def test_only_an_admin_imports_and_duplicates_are_refused(api):  # noqa: F811
    client = TestClient(create_app())
    assert _import(client, user=CREATOR).status_code == 403
    created = _import(client)
    assert created.status_code == 201, created.text
    assert {n["code"] for n in created.json()} == {"ART", "MATH", "OLD"}
    again = _import(client, content="code,name\nMATH,Maths again\n")
    assert again.status_code == 422
    assert "already registered" in again.json()["error"]["message"]


def test_bad_type_and_bad_files_are_refused(api):  # noqa: F811
    client = TestClient(create_app())
    lower = _import(client, taxonomy_type="k12_subject")
    assert lower.status_code == 422
    missing = _import(client, content="code,label\nX,Y\n")
    assert missing.status_code == 422
    assert "name" in missing.json()["error"]["message"]


def test_inactive_flag_is_read_from_the_file(api):  # noqa: F811
    client = TestClient(create_app())
    _import(client)
    listed = client.get(
        "/api/v1/usmo/taxonomy/nodes?taxonomy_type=K12_SUBJECT",
        headers=headers(CREATOR, TENANT_A),
    ).json()
    flags = {n["code"]: n["is_active"] for n in listed}
    assert flags == {"ART": True, "MATH": True, "OLD": False}


def test_readers_see_nodes_and_viewers_do_not(api):  # noqa: F811
    client = TestClient(create_app())
    _import(client)
    assert (
        client.get("/api/v1/usmo/taxonomy/nodes", headers=headers(SME, TENANT_A)).status_code == 200
    )
    assert (
        client.get("/api/v1/usmo/taxonomy/nodes", headers=headers(VIEWER, TENANT_A)).status_code
        == 403
    )


def test_other_tenant_sees_nothing(api):  # noqa: F811
    client = TestClient(create_app())
    _import(client)
    assert (
        client.get("/api/v1/usmo/taxonomy/nodes", headers=headers(OTHER_CREATOR, TENANT_B)).json()
        == []
    )


def test_active_names_helper_is_tenant_scoped(api, database):  # noqa: F811
    client = TestClient(create_app())
    _import(client)
    from spine_platform.db.session import TenantContext, TenantSession

    engine = runtime(database, "test_api")
    try:
        with (
            TenantSession(engine, scope=TenantContext(TENANT_A, CREATOR)) as session,
            session.begin(),
        ):
            assert active_names(session, "K12_SUBJECT") == {
                "MATH": "Mathematics",
                "ART": "Visual art",
            }
        with (
            TenantSession(engine, scope=TenantContext(TENANT_B, OTHER_CREATOR)) as session,
            session.begin(),
        ):
            assert active_names(session, "K12_SUBJECT") == {}
    finally:
        engine.dispose()


def test_nodes_are_immutable_for_the_api_role(api, database):  # noqa: F811
    client = TestClient(create_app())
    _import(client)
    api_engine = runtime(database, "test_api")
    try:
        for statement in [
            "UPDATE tenant_taxonomy_nodes SET name = 'changed'",
            "DELETE FROM tenant_taxonomy_nodes",
        ]:
            with pytest.raises(sa.exc.DBAPIError):
                with api_engine.begin() as c:
                    c.execute(sa.text(statement))
    finally:
        api_engine.dispose()
