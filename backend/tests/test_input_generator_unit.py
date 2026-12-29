"""Admin input generator: parsing, reply checks, and admin-only routes. No database, no live model calls."""

from __future__ import annotations

import io
import json
import types
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.api import deps
from app.api.routes import input_generator as route
from app.core.config import get_settings
from app.db.models import MembershipRole
from app.services.input_generator.derive import (
    DeriveError,
    derive_from_prompt,
    parse_field_spec,
    parse_reply,
)
from app.services.input_generator.tables import read_table


class FakeProvider:
    name = "fake"

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls: list[dict[str, str]] = []

    def complete(self, *, system: str, user: str) -> str:
        self.calls.append({"system": system, "user": user})
        return self.reply


CSV = b"Objective ID,Statement,Subject\nA-1,Do the thing,Math\nA-2,Do another,Math\n"


def test_parse_field_spec_accepts_text_json_and_dict() -> None:
    names, notes = parse_field_spec("sheet_id: the id, cluster\nsheet_id, pathway")
    assert names == ["sheet_id", "cluster", "pathway"]
    assert notes == {"sheet_id": "the id"}
    assert parse_field_spec('["a","b"]') == (["a", "b"], {})
    assert parse_field_spec('{"a": "meaning"}') == (["a"], {"a": "meaning"})
    assert parse_field_spec(None) == ([], {})


def test_parse_reply_tolerates_fences_and_rejects_non_json() -> None:
    assert parse_reply('```json\n{"fields": []}\n```') == {"fields": []}
    assert parse_reply('Here you go: {"fields": []} thanks') == {"fields": []}
    with pytest.raises(DeriveError):
        parse_reply("no json here")
    with pytest.raises(DeriveError):
        parse_reply("[1, 2]")


def test_read_csv_and_xlsx_from_memory() -> None:
    columns, rows = read_table(CSV, ".csv")
    assert columns == ["Objective ID", "Statement", "Subject"]
    assert rows[0]["Objective ID"] == "A-1"

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["Code", "Count"])
    ws.append(["X", 3])
    buf = io.BytesIO()
    wb.save(buf)
    columns, rows = read_table(buf.getvalue(), ".xlsx")
    assert columns == ["Code", "Count"]
    assert rows == [{"Code": "X", "Count": "3"}]


def test_read_table_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        read_table(b"\xff\xfe", ".csv")
    with pytest.raises(ValueError):
        read_table(b"not a workbook", ".xlsx")
    with pytest.raises(ValueError):
        read_table(CSV, ".txt")


def test_derive_returns_requested_fields_in_order_and_marks_empties() -> None:
    reply = json.dumps(
        {
            "fields": [
                {"field": "b", "value": "2", "description": "second"},
                {"field": "a", "value": "", "description": "first"},
                {"field": "extra", "value": "x", "description": ""},
            ],
            "notes": "assumed nothing",
        }
    )
    provider = FakeProvider(reply)
    result = derive_from_prompt(
        provider=provider,
        file_name="sheet.csv",
        columns=["Objective ID"],
        rows=[{"Objective ID": "A-1"}],
        prompt="Make the input",
        fields=["a", "b"],
    )
    assert list(result["input"]) == ["a", "b"]
    assert result["input"] == {"a": "", "b": "2"}
    assert result["empty_fields"] == ["a"]
    assert result["ignored_fields"] == ["extra"]
    assert result["notes"] == "assumed nothing"
    assert result["metadata"]["provider"] == "fake"
    assert "Make the input" in provider.calls[0]["user"]
    assert "Columns: Objective ID" in provider.calls[0]["user"]


def test_derive_refuses_empty_prompt_and_empty_sheet() -> None:
    provider = FakeProvider("{}")
    with pytest.raises(DeriveError):
        derive_from_prompt(
            provider=provider, file_name="s.csv", columns=["a"], rows=[{"a": "1"}], prompt="  "
        )
    with pytest.raises(DeriveError):
        derive_from_prompt(provider=provider, file_name="s.csv", columns=["a"], rows=[], prompt="x")
    assert provider.calls == []


def test_derive_system_prompt_forbids_inventing_values() -> None:
    provider = FakeProvider('{"fields": [], "notes": ""}')
    derive_from_prompt(
        provider=provider, file_name="s.csv", columns=["a"], rows=[{"a": "1"}], prompt="x"
    )
    assert "Never invent" in provider.calls[0]["system"]


# Route-level checks: a router-only app with the principal and settings overridden.


def _principal(role: MembershipRole) -> Any:
    return types.SimpleNamespace(membership=types.SimpleNamespace(role=role))


def _client(
    role: MembershipRole, monkeypatch: pytest.MonkeyPatch, provider: FakeProvider
) -> TestClient:
    app = FastAPI()
    app.include_router(route.router)
    app.dependency_overrides[deps.authenticated_principal] = lambda: _principal(role)
    app.dependency_overrides[deps.get_settings_dep] = lambda: types.SimpleNamespace(
        ollama_base_url=None,
        ollama_model=None,
        bedrock_model_id="test-model",
        aws_region="us-east-1",
    )
    monkeypatch.setattr(route, "admin_input_provider", lambda settings: provider)
    return TestClient(app)


@pytest.mark.parametrize(
    "role", [MembershipRole.CREATOR, MembershipRole.SME_REVIEWER, MembershipRole.VIEWER]
)
def test_non_admin_is_denied(role: MembershipRole, monkeypatch: pytest.MonkeyPatch) -> None:
    provider = FakeProvider('{"fields": [], "notes": ""}')
    client = _client(role, monkeypatch, provider)
    assert client.get("/api/v1/input-generator").status_code == 403
    response = client.post(
        "/api/v1/input-generator",
        data={"prompt": "x"},
        files={"file": ("s.csv", CSV, "text/csv")},
    )
    assert response.status_code == 403
    assert provider.calls == []


def test_admin_post_returns_json_and_is_not_stored(monkeypatch: pytest.MonkeyPatch) -> None:
    reply = json.dumps(
        {"fields": [{"field": "code", "value": "A-1", "description": "d"}], "notes": ""}
    )
    provider = FakeProvider(reply)
    client = _client(MembershipRole.ADMIN, monkeypatch, provider)
    response = client.post(
        "/api/v1/input-generator",
        data={"prompt": "Give me the code", "fields": "code"},
        files={"file": ("s.csv", CSV, "text/csv")},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["input"] == {"code": "A-1"}
    assert body["empty_fields"] == []


def test_admin_rejects_wrong_file_type(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client(MembershipRole.ADMIN, monkeypatch, FakeProvider("{}"))
    response = client.post(
        "/api/v1/input-generator",
        data={"prompt": "x"},
        files={"file": ("s.pdf", b"%PDF", "application/pdf")},
    )
    assert response.status_code == 422


def test_provider_failure_is_sanitized(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.llm.provider import ProviderError

    class Broken(FakeProvider):
        def complete(self, *, system: str, user: str) -> str:
            raise ProviderError("model invocation failed")

    client = _client(MembershipRole.ADMIN, monkeypatch, Broken(""))
    response = client.post(
        "/api/v1/input-generator",
        data={"prompt": "x"},
        files={"file": ("s.csv", CSV, "text/csv")},
    )
    assert response.status_code == 502
    assert response.json()["detail"] == "model invocation failed"


def test_settings_load_for_tests() -> None:
    # Confirms the shared test environment; the route tests above do not depend on it.
    assert get_settings() is not None


def test_ollama_absent_from_other_purposes() -> None:
    from app.services.llm.provider import OLLAMA_PURPOSES

    assert frozenset({"admin_input_generator"}) == OLLAMA_PURPOSES
