import time
from threading import Event, Thread

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from spine_platform.main import authorize_request, create_app
from spine_platform.worker import STALE_SECONDS, healthy, run


def test_liveness_is_explicitly_public_and_not_readiness():
    with TestClient(create_app()) as client:
        assert client.get("/health").json() == {"status": "ok"}
        for path in ["/ready", "/docs", "/openapi.json"]:
            assert client.get(path).status_code == 404
        # /mcp is mounted, so it answers; without a bearer token it must refuse (deny by default).
        assert client.post("/mcp/", json={}).status_code == 401
        # Ported spine routes exist but deny unauthenticated callers.
        assert client.get("/api/v1/spines").status_code == 401


@pytest.mark.parametrize(
    "headers", [{}, {"Authorization": "Bearer anything"}, {"X-Dev-User-Id": "untrusted"}]
)
def test_inv5_future_routes_default_to_deny(headers):
    app = create_app()

    @app.get("/future-business-route")
    def protected():
        pytest.fail("Business handler must never execute before authorization")

    @app.get("/health-lookalike")
    def health_lookalike():
        pytest.fail("A similar path must not inherit the liveness exception")

    with TestClient(app) as client:
        for path in ["/future-business-route", "/health-lookalike"]:
            response = client.get(path, headers=headers)
            assert response.status_code == 401
            assert response.json() == {
                "error": {"code": "AUTH_REQUIRED", "message": "Authentication required"}
            }


def test_every_registered_route_has_explicit_default_authorization():
    app: FastAPI = create_app()
    for route in app.routes:
        if not isinstance(route, APIRoute):
            # The only mount is /mcp, which has its own bearer middleware (tests/test_mcp_reads.py).
            assert route.path == "/mcp"
            continue
        assert authorize_request in [dependency.call for dependency in route.dependant.dependencies]


def test_worker_health_fails_closed_for_missing_stale_and_future_heartbeat(tmp_path):
    heartbeat = tmp_path / "worker"
    assert not healthy(heartbeat)
    heartbeat.touch()
    now = heartbeat.stat().st_mtime
    assert healthy(heartbeat, now=now)
    assert not healthy(heartbeat, now=now + STALE_SECONDS + 1)
    assert not healthy(heartbeat, now=now - 2)


def test_worker_heartbeat_and_clean_shutdown(tmp_path):
    stop = Event()
    path = tmp_path / "heartbeat"
    worker = Thread(target=run, args=(stop, path), kwargs={"interval": 0.01})
    worker.start()
    try:
        deadline = time.monotonic() + 3
        while not healthy(path) and time.monotonic() < deadline:
            time.sleep(0.01)
        assert healthy(path)
    finally:
        stop.set()
        worker.join(timeout=3)
    assert not worker.is_alive()
    assert not path.exists()
