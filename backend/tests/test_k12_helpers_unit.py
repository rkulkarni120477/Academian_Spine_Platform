"""Unit tests for the K-12 pure helpers (no DB, no model calls)."""

from __future__ import annotations

from app.services.k12.matching import (
    assign_matching_standards,
    best_score,
    filled_standards,
    text_similarity,
)
from app.services.k12.reference import build_ref_index, source_granularity
from app.services.k12.subjects import (
    group_rows_by_subject,
    normalize_k12_subject,
    normalize_row_subjects,
)


def test_subject_strips_outline_domain_outcome_and_pathway() -> None:
    assert normalize_k12_subject("1. Domain Networking") == "Networking"
    assert normalize_k12_subject("Outcome 2.1 Databases") == "Databases"
    assert normalize_k12_subject("Cybersecurity Pathway") == "Cybersecurity"
    assert normalize_k12_subject("Software Development Career Cluster") == ""


def test_subject_rejects_cluster_pathway_edition_and_sentences() -> None:
    assert normalize_k12_subject("Networking", cluster="", pathway="Networking") == ""
    assert normalize_k12_subject("Level 2, 2019 edition") == ""
    assert (
        normalize_k12_subject(
            "Students will design and test a secure network architecture for a small office."
        )
        == ""
    )
    assert normalize_k12_subject("") == ""


def test_normalize_row_subjects_keeps_uncleanable_values() -> None:
    rows = [
        {"k12_subject": "1. Domain Ethics"},
        {"k12_subject": "Students will write a long standard sentence that never ends."},
    ]
    normalize_row_subjects(rows)
    assert rows[0]["k12_subject"] == "Ethics"
    assert rows[1]["k12_subject"].startswith("Students will")


def test_group_rows_by_subject_keeps_first_appearance_and_inner_order() -> None:
    rows = [
        {"k12_subject": "A", "n": 1},
        {"k12_subject": "B", "n": 2},
        {"k12_subject": "A", "n": 3},
    ]
    group_rows_by_subject(rows)
    assert [r["n"] for r in rows] == [1, 3, 2]


def test_source_granularity_detects_parent_and_topic_notes() -> None:
    assert source_granularity("Parent or summary only: list") == "parent"
    assert source_granularity("note: topic list only") == "topic"
    assert source_granularity("full competency list") == ""
    assert source_granularity("") == ""


def test_ref_index_is_positional_and_skips_failed_extracts() -> None:
    sources = {
        "texas": {
            "status": "ok",
            "items": [{"id": "T-1", "text": "one"}, {"id": "T-2", "text": "two"}],
        },
        "ohio": {"status": "failed", "items": [{"id": "O-1", "text": "x"}]},
        "california": {"status": "ok", "items": [{"id": "C-1", "text": "c"}]},
    }
    index = build_ref_index(sources)
    assert set(index) == {"TX1", "TX2", "CA1"}
    assert index["TX2"]["id"] == "T-2"
    assert index["TX2"]["prefix"] == "tx"
    assert index["CA1"]["prefix"] == "ca"


def test_ref_index_certificate_refs_use_set_prefix_and_credential_uri() -> None:
    certs = {
        "CERT2": {
            "set_key": "comptia",
            "credentials": [
                {
                    "status": "ok",
                    "url": "https://example.invalid/c",
                    "items": [{"id": "A", "text": "a"}],
                },
                {"status": "none", "items": [{"id": "skip", "text": "s"}]},
                {
                    "status": "ok",
                    "items": [{"id": "B", "text": "b", "uri": "https://example.invalid/b"}],
                },
            ],
        }
    }
    index = build_ref_index({}, certs)
    assert index["CERT2" + "1"]["prefix"] == "cert__comptia"
    assert index["CERT21"]["uri"] == "https://example.invalid/c"
    assert index["CERT22"]["uri"] == "https://example.invalid/b"
    assert "CERT23" not in index


def test_text_similarity_uses_shorter_side_and_ignores_stopwords() -> None:
    assert text_similarity("", "anything") == 0.0
    assert text_similarity("Configure the network", "configure network switches and routers") == 1.0
    assert 0 < text_similarity("apply encryption", "encryption keys") < 1


def test_filled_standards_skips_empty_slots_and_collects_certificates() -> None:
    row = {
        "ca_id": "CA.1",
        "ca_text": "Build a LAN",
        "tx_id": "",
        "tx_text": "orphan text",
        "cert__comptia_id": "N10",
        "cert__comptia_text": "Describe networking",
    }
    prefixes = [p for p, _i, _t in filled_standards(row)]
    assert prefixes == ["ca", "cert__comptia"]


def test_assign_matching_standards_prefers_best_text_and_spreads_states() -> None:
    rows = [{"usmo": "Build a local network"}, {"usmo": "Encrypt database backups"}]
    slots = [
        ("ca", "CA.1", "Build a local area network"),
        ("tx", "TX.9", "Encrypt backups of databases"),
    ]
    assigned = assign_matching_standards(rows, [0, 1], slots)
    assert assigned == {0: "ca", 1: "tx"}


def test_assign_matching_standards_reuses_best_state_for_extra_row() -> None:
    rows = [{"usmo": "Build a network"}, {"usmo": "Build network switches"}]
    slots = [("ca", "CA.1", "Build a network")]
    assigned = assign_matching_standards(rows, [0, 1], slots)
    assert assigned == {0: "ca", 1: "ca"}


def test_assign_matching_standards_empty_slots_assigns_nothing() -> None:
    assert assign_matching_standards([{"usmo": "x"}], [0], []) == {}


def test_best_score_zero_without_slots() -> None:
    assert best_score("anything", []) == 0.0
