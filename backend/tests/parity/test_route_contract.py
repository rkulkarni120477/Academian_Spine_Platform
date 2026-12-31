"""Phase A contract: the target's routes and RBAC roles must match the reference.

The golden (``golden/route_contract.json``) records every API route with its HTTP methods and
the dependency callables FastAPI resolves for it, plus the RBAC roles and capability grants.
Routes are recorded from the reference app and compared here. INV-9: role meanings are preserved.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.parity import capture

GOLDEN = Path(__file__).resolve().parent / "golden" / "route_contract.json"


@pytest.fixture(scope="module")
def golden() -> dict[str, Any]:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def target_contract() -> dict[str, Any]:
    return capture.capture_route_contract()


def test_roles_match_reference(target_contract: dict[str, Any], golden: dict[str, Any]) -> None:
    assert target_contract["roles"]["user_roles"] == golden["roles"]["user_roles"]


def test_capability_grants_match_reference(target_contract: dict[str, Any], golden: dict[str, Any]) -> None:
    assert target_contract["roles"]["capability_roles"] == golden["roles"]["capability_roles"]


def test_route_list_matches_reference(target_contract: dict[str, Any], golden: dict[str, Any]) -> None:
    target_routes = {(r["path"], tuple(r["methods"])) for r in target_contract["routes"]}
    golden_routes = {(r["path"], tuple(r["methods"])) for r in golden["routes"]}
    assert sorted(golden_routes - target_routes) == [], "routes in reference but missing from target"
    assert sorted(target_routes - golden_routes) == [], "routes in target but not in reference"


def test_every_business_route_resolves_an_authorisation_dependency(target_contract: dict[str, Any]) -> None:
    # INV-5: deny by default. Every non-docs route must depend on a callable from the auth package.
    public_prefixes = ("/docs", "/openapi.json", "/redoc", "/health", "/.well-known")
    unguarded = [
        r["path"]
        for r in target_contract["routes"]
        if not r["path"].startswith(public_prefixes)
        and not any(".auth." in dep or "dependencies" in dep for dep in r["dependencies"])
    ]
    assert unguarded == [], f"routes without an auth dependency: {unguarded}"
