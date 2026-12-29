"""Unit tests for K-12 params block, reply schema and row extraction (no DB, no model calls)."""

from __future__ import annotations

import json

import pytest

from app.services.k12.params import K12Inputs, k12_output_schema, k12_params_block
from app.services.k12.reference import build_ref_index
from app.services.k12.rows import K12ParseError, extract_k12_rows, salvage_json_objects

SOURCE_EXTRACTS = {
    "texas": {
        "status": "ok",
        "document_id": "doc-tx",
        "items": [
            {"id": "TX.1", "text": "Configure a network switch.", "group": "Networking"},
            {"id": "TX.2", "text": "Document a fault.", "group": "Networking"},
        ],
    },
    "ohio": {"status": "failed", "items": []},
}
CERT_EXTRACTS = {
    "CERTB": {
        "set_label": "Set one",
        "credentials": [
            {
                "status": "ok",
                "name": "Cert A",
                "url": "https://cert.example/a",
                "items": [{"id": "A.1", "text": "Explain routing."}],
            }
        ],
    }
}


def _inputs() -> K12Inputs:
    return K12Inputs(
        cluster="Information Technology",
        pathway="Networking",
        sets=[
            {
                "foundation_standards": "Networking basics",
                "target_credentials": "",
                "credential_blueprint": "",
            }
        ],
        source_links={"texas": "https://tea.example/tx", "ohio": "https://oh.example/s"},
    )


def test_params_block_lists_refs_and_marks_failed_sources() -> None:
    block = k12_params_block(_inputs(), ["  note  ", ""], SOURCE_EXTRACTS, CERT_EXTRACTS)
    assert "K12_PATHWAY: Networking" in block
    assert "EVIDENCE: note" in block
    assert "- ref: TX1 | id: TX.1" in block and "- ref: TX2 | id: TX.2" in block
    assert "URL: (not provided)" in block  # california has no URL
    assert "PAGE EXTRACT status=failed" in block  # ohio extract failed
    assert "- ref: CERTB1 | id: A.1" in block
    assert "CERTIFICATE: Cert A" in block


def test_params_block_genesis_omits_sources() -> None:
    block = k12_params_block(_inputs(), genesis=True)
    assert "STANDARDS SOURCES:" not in block
    assert "DRAFT MODE" in block


def test_output_schema_restricts_refs_to_usable_sources() -> None:
    schema = k12_output_schema({"texas"}, certificate=False)
    row = schema["properties"]["rows"]["items"]
    assert row["required"] == ["k12_subject", "usmo", "objectives", "refs"]
    assert "(prefixes: TX)" in row["properties"]["refs"]["description"]


def test_extract_maps_refs_to_exact_id_text_and_cert_uri() -> None:
    index = build_ref_index(SOURCE_EXTRACTS, CERT_EXTRACTS)
    reply = json.dumps(
        {
            "rows": [
                {
                    "k12_subject": "Networking",
                    "usmo": "Configure a network switch",
                    "objectives": [],
                    "refs": ["tx1", "TX1"],
                },
                {
                    "k12_subject": "Networking",
                    "usmo": "Explain routing",
                    "objectives": ["Explain routing", "Explain routing"],
                    "refs": ["CERTB1", "ZZ9"],
                },
            ]
        }
    )
    warnings: list[str] = []
    rows = extract_k12_rows(reply, index, warnings)
    assert rows[0]["usmo"] == "Configure a network switch."
    assert rows[0]["tx_id"] == "TX.1"
    assert rows[0]["tx_text"] == "Configure a network switch."
    assert rows[0]["tx_relationship"] == "requires_review"
    assert rows[0]["refs"] == ["TX1"]
    assert rows[1]["cert__certb_id"] == "A.1"
    assert rows[1]["cert__certb_uri"] == "https://cert.example/a"
    assert rows[1]["usmo_objectives"] == ["Explain routing."]
    assert warnings == ["Row 2: unknown source ref ZZ9 was dropped"]


def test_extract_drops_blank_and_duplicate_usmos() -> None:
    reply = json.dumps({"rows": [{"usmo": "  "}, {"usmo": "Do it."}, {"usmo": "do it"}]})
    rows = extract_k12_rows(reply, {})
    assert [r["usmo"] for r in rows] == ["Do it."]


def test_extract_rejects_bad_json() -> None:
    with pytest.raises(K12ParseError):
        extract_k12_rows("not json", {})
    with pytest.raises(K12ParseError):
        extract_k12_rows('{"items": []}', {})


def test_salvage_keeps_complete_objects_from_truncated_reply() -> None:
    cut = '{"rows": [{"usmo": "One."}, {"usmo": "Two."}, {"usmo": "Thr'
    assert [o["usmo"] for o in salvage_json_objects(cut)] == ["One.", "Two."]
    assert salvage_json_objects("no array here") == []
