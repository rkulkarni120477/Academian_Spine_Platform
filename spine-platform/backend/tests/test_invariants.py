"""One place that checks invariants INV-1 to INV-9 (see docs/Phases.md section 3).

Each test names its invariant. Where an invariant is proven by another file, the test here
checks the wiring and points at that file.
"""

import json
import re
import subprocess
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from fastapi.routing import APIRoute
from test_enrichment import ENRICH_VERSION, ROW_1, world  # noqa: F401 - world is a fixture
from test_spine_core_api import (
    TENANT_A,
    TENANT_B,
    api,  # noqa: F401 - api is a fixture
)

from spine_platform.export.national import NATIONAL_HEADER, build_national_csv
from spine_platform.main import create_app

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parents[1]
CAPABILITIES = BACKEND / "src" / "spine_platform" / "auth" / "capabilities.json"
CRE_PROFILE = BACKEND / "src" / "spine_platform" / "export" / "cre" / "assets" / "cre_usmo_v1.json"
LOCAL_LOGIN_PATH = "/api/v1/auth/local/login"
LOCAL_TENANTS_PATH = "/api/v1/auth/local/tenants"
ROLES = {"CREATOR", "SME_REVIEWER", "ADMIN", "VIEWER"}


def test_inv1_rls_hides_other_tenants_rows_without_a_filter(world):  # noqa: F811
    """INV-1: a query with no tenant filter still returns only the caller's tenant."""
    api_engine = world["api_engine"]
    with api_engine.begin() as c:
        c.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT_B)})
        other = c.execute(sa.text("SELECT count(*) FROM spine_rows")).scalar_one()
    with api_engine.begin() as c:
        c.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT_A)})
        own = c.execute(sa.text("SELECT count(*) FROM spine_rows")).scalar_one()
    assert other == 0
    assert own >= 2  # the fixture's two rows for tenant A
    with api_engine.begin() as c:
        assert c.execute(sa.text("SELECT count(*) FROM spine_rows")).scalar_one() == 0


def test_inv2_national_export_is_exactly_14_columns_and_cre_profile_is_233():
    """INV-2: the national header and CSV rows have 14 columns; the CRE profile declares 233."""
    assert len(NATIONAL_HEADER) == 14
    body = build_national_csv([]).decode("utf-8-sig").splitlines()
    assert len(body[0].split(",")) == 14
    assert json.loads(CRE_PROFILE.read_text(encoding="utf-8"))["column_count"] == 233
    # The byte-level CRE 233-column comparison against the reference is test_cre_export_parity.py.


def test_inv3_and_inv6_the_worker_and_api_cannot_record_an_approval(world):  # noqa: F811
    """INV-3, INV-6: only the human approver role can write an approval. The full flow is in
    test_enrichment.py (proposal, no approval, commit refused) and test_enrichment_apply.py.
    """
    for name in ("worker", "api_engine"):
        with pytest.raises(sa.exc.DBAPIError) as raised, world[name].begin() as c:
            c.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT_A)})
            c.execute(
                sa.text(
                    "INSERT INTO action_approvals (id, tenant_id, proposal_id, proposal_hash, "
                    "approved_by, actor_kind, approved_change) VALUES (:id, :t, :p, :h, :u, "
                    "'HUMAN', '{}')"
                ),
                {
                    "id": uuid.uuid4(),
                    "t": TENANT_A,
                    "p": uuid.uuid4(),
                    "h": "0" * 64,
                    "u": uuid.uuid4(),
                },
            )
        assert "permission denied" in str(raised.value).lower(), name


def test_inv4_approved_version_rows_cannot_be_inserted_or_changed(world):  # noqa: F811
    """INV-4: changing an approved version's content is refused, by the database."""
    with world["owner"].begin() as c:
        c.execute(sa.text("SET LOCAL session_replication_role = replica"))
        c.execute(
            sa.text("UPDATE spine_versions SET status = 'APPROVED' WHERE id = :id"),
            {"id": ENRICH_VERSION},
        )
    with pytest.raises(sa.exc.DBAPIError) as raised, world["api_engine"].begin() as c:
        c.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT_A)})
        c.execute(
            sa.text("UPDATE spine_rows SET suggested_instr_hours = 99 WHERE id = :id"),
            {"id": ROW_1},
        )
    assert "Approved version content is immutable" in str(raised.value)


def test_inv5_every_api_route_declares_a_capability():
    """INV-5: a route without an explicit capability is a deny-by-default failure."""
    app = create_app()
    api_routes = [r for r in app.routes if isinstance(r, APIRoute) and r.path.startswith("/api/")]
    assert api_routes
    unmarked = [r.path for r in api_routes if not hasattr(r.endpoint, "spine_capability")]
    # The local login and the local tenant directory are the only public API routes: there is
    # no session before them. Both return 404 outside SPINE_ENV=local.
    assert unmarked == [LOCAL_LOGIN_PATH, LOCAL_TENANTS_PATH]


def test_inv7_no_aws_credentials_in_tracked_or_new_files():
    """INV-7: no access key, secret key or bearer token value in any non-ignored repo file."""
    listed = subprocess.run(
        ["git", "-C", str(REPO), "ls-files", "--cached", "--others", "--exclude-standard"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    key_id = re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")
    secret = re.compile(r"aws_secret_access_key\s*[=:]\s*['\"]?[A-Za-z0-9/+=]{30,}")
    bearer = re.compile(r"AWS_BEARER_TOKEN_BEDROCK\s*=\s*\S{8,}")
    hits = []
    for rel in listed:
        if rel.endswith((".png", ".xlsx", ".pyc", ".woff2", ".ico")):
            continue
        path = REPO / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern in (key_id, secret, bearer):
            if pattern.search(text):
                hits.append(rel)
    assert hits == []


def test_inv8_no_ha_or_dr_is_built_in_the_infrastructure_template():
    """INV-8: single instance. The network template check lives in infra/tests/test_network.py
    (test_two_az_subnets_do_not_add_replicas_or_failover). This test checks that no replica,
    Multi-AZ or failover setting appears in the infra folder."""
    infra = REPO / "spine-platform" / "infra"
    if not infra.exists():
        infra = REPO / "infra"
    text = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in infra.rglob("*")
        if p.is_file()
        and p.suffix in {".json", ".yaml", ".yml", ".py", ".ts"}
        and "node_modules" not in p.parts
        and "tests" not in p.parts
    )
    assert not re.search(r'"MultiAZ"\s*:\s*true', text)
    assert not re.search(r"MultiAZ\s*[:=]\s*true", text, re.I)
    assert not re.search(r"ReadReplica|FailoverMode|AutoScalingPolicy", text)


def test_inv9_only_the_existing_roles_exist_in_the_capability_map():
    """INV-9: the role names are unchanged (CREATOR, SME_REVIEWER, ADMIN, VIEWER)."""
    capabilities = json.loads(CAPABILITIES.read_text(encoding="utf-8"))
    used = {role for cap in capabilities for role in cap["roles"]}
    assert used <= ROLES, used - ROLES
    assert used == ROLES  # every role is still granted something
