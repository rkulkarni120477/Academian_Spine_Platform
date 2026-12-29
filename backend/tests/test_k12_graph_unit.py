"""K-12 graph and DRAFT service unit tests. Fake provider only: no model call, no database."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from app.agents.k12_graph import build_graph, run_k12
from app.db.models import MembershipRole
from app.services.k12.params import K12Inputs
from app.services.k12.service import K12ServiceError, generate_k12_draft, national_fields
from app.services.spine.authoring import ForbiddenError
from app.services.spine.contract import FIELD_TO_HEADER

_SPINE_MARKER = "Return ONLY one JSON object"


class FakeProvider:
    """Returns ``rows_reply`` for the extraction stage and an empty object for the other stages."""

    name = "fake"

    def __init__(self, rows_reply: str) -> None:
        self.rows_reply = rows_reply
        self.calls: list[str] = []

    def complete(self, *, system: str, user: str) -> str:
        self.calls.append(system)
        return self.rows_reply if _SPINE_MARKER in system else "{}"


def _extract(items: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "source_key": "texas",
        "status": "ok",
        "items": items,
        "notes": "",
        "url": "https://example.org/tx",
    }


ITEMS = [
    {
        "id": "TX-1",
        "text": "Identify a network switch.",
        "relevance": "core",
        "group": "Networking",
    },
    {"id": "TX-2", "text": "Explain a routing table.", "relevance": "core", "group": "Networking"},
]
INPUTS = K12Inputs(
    cluster="Information Technology",
    cluster_code="IT",
    pathway="Networking",
    pathway_code="NET",
    source_links={"texas": "https://example.org/tx"},
)


def _reply(rows: list[dict[str, Any]]) -> str:
    return json.dumps({"rows": rows})


def test_graph_builds_rows_from_extract_refs_and_drops_unknown_refs() -> None:
    provider = FakeProvider(
        _reply(
            [
                {
                    "k12_subject": "Networking",
                    "usmo": "Identify a network switch",
                    "objectives": [],
                    "refs": ["TX1", "ZZ9"],
                }
            ]
        )
    )
    state = run_k12(provider, INPUTS, source_extracts={"texas": _extract(ITEMS)})
    built = state["build"].rows
    assert len(built) == 1
    assert built[0]["course_id_national"] == "K12-IT-NET-001"
    assert built[0]["k12_fields"]["tx_id"] == "TX-1"
    assert built[0]["k12_fields"]["tx_text"] == "Identify a network switch."
    assert any("ZZ9" in w for w in state["warnings"])
    assert provider.calls and _SPINE_MARKER in provider.calls[0]


def test_model_supplied_ids_and_uris_are_never_stored() -> None:
    provider = FakeProvider(
        _reply(
            [
                {
                    "k12_subject": "Networking",
                    "usmo": "Identify a network switch.",
                    "objectives": [],
                    "refs": ["TX1"],
                    "tx_id": "MODEL-INVENTED",
                    "tx_uri": "https://invented.example",
                    "usmo_id": "USMO-000001",
                }
            ]
        )
    )
    state = run_k12(provider, INPUTS, source_extracts={"texas": _extract(ITEMS)})
    fields = state["build"].rows[0]["k12_fields"]
    assert fields["tx_id"] == "TX-1"
    assert fields["tx_uri"] == ""
    assert state["build"].rows[0]["usmo_id"] == ""


def test_usmo_ids_come_only_from_supplied_candidates() -> None:
    provider = FakeProvider(
        _reply(
            [
                {
                    "k12_subject": "N",
                    "usmo": "Identify a network switch.",
                    "objectives": [],
                    "refs": ["TX1"],
                },
                {
                    "k12_subject": "N",
                    "usmo": "Explain a routing table.",
                    "objectives": [],
                    "refs": ["TX2"],
                },
            ]
        )
    )
    state = run_k12(
        provider,
        INPUTS,
        source_extracts={"texas": _extract(ITEMS)},
        usmo_ids={"identify a network switch.": "USMO-AAAAAA"},
    )
    rows = state["build"].rows
    assert rows[0]["usmo_id"] == "USMO-AAAAAA"
    assert rows[1]["usmo_id"] == ""
    assert any("left blank" in w for w in state["build"].warnings)


def test_truncated_reply_keeps_complete_rows() -> None:
    complete = {
        "k12_subject": "N",
        "usmo": "Identify a network switch.",
        "objectives": [],
        "refs": ["TX1"],
    }
    truncated = '{"rows": [' + json.dumps(complete) + ', {"k12_subject": "N", "usmo": "Explain'
    provider = FakeProvider(truncated)
    state = run_k12(provider, INPUTS, source_extracts={"texas": _extract(ITEMS)})
    assert len(state["build"].rows) == 1
    assert any("not valid JSON" in w for w in state["warnings"])


def test_unparseable_reply_yields_no_rows_without_raising() -> None:
    provider = FakeProvider("not json at all")
    state = run_k12(provider, INPUTS, source_extracts={"texas": _extract(ITEMS)})
    assert state["build"].rows == []


def test_graph_result_carries_no_status_or_approval_fields() -> None:
    provider = FakeProvider(
        _reply([{"k12_subject": "N", "usmo": "Identify a switch.", "objectives": [], "refs": []}])
    )
    state = run_k12(provider, INPUTS)
    flat = json.dumps(state["build"].rows, default=str).lower()
    for forbidden in ("approved", "published", "in_review", '"status"'):
        assert forbidden not in flat


def test_build_graph_compiles_around_any_provider() -> None:
    assert build_graph(FakeProvider("{}")) is not None


def test_national_projection_has_exactly_the_fourteen_columns() -> None:
    row = {
        "course_id_national": "K12-IT-NET-001",
        "national_cluster": "IT",
        "national_pathway": "Networking",
        "competency_domain": "Networking",
        "national_skill_statement": "Identify a switch.",
        "k12_fields": {"tx_id": "TX-1"},
    }
    values = national_fields(row)
    assert set(values) == set(FIELD_TO_HEADER)
    assert len(values) == 14
    assert values["course_id_national"] == "K12-IT-NET-001"
    assert values["national_skill_statement"] == "Identify a switch."


def test_viewer_is_denied_before_any_model_call() -> None:
    provider = FakeProvider(_reply([]))
    principal = SimpleNamespace(
        membership=SimpleNamespace(role=MembershipRole.VIEWER), user=SimpleNamespace(id=None)
    )
    spine = SimpleNamespace(created_by=None, id=None)
    with pytest.raises(ForbiddenError):
        generate_k12_draft(
            None,  # type: ignore[arg-type]
            principal,  # type: ignore[arg-type]
            spine,  # type: ignore[arg-type]
            provider,
            inputs=INPUTS,
        )
    assert provider.calls == []


def test_empty_result_is_a_fixed_error_code() -> None:
    assert K12ServiceError("no_valid_rows").code == "no_valid_rows"
