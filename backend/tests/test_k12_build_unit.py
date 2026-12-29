"""Unit tests for K-12 row building, source errors and the completion note. No DB, no model."""

from __future__ import annotations

from app.services.k12.build import (
    build_k12_rows,
    completion_summary,
    generation_errors,
    source_disposition,
)

LINKS = {"texas": "https://example.org/tx", "california": "https://example.org/ca"}


def _item(item_id: str, text: str, relevance: str = "core") -> dict[str, str]:
    return {"id": item_id, "text": text, "relevance": relevance}


def _extract(key: str, items: list[dict[str, str]], **extra: object) -> dict[str, object]:
    return {"source_key": key, "status": "ok", "items": items, "notes": "", **extra}


def _row(
    usmo: str, *, subject: str = "Networking", tx_id: str = "", tx_text: str = ""
) -> dict[str, object]:
    return {
        "k12_subject": subject,
        "usmo": usmo,
        "usmo_objectives": [],
        "refs": ["TX1"] if tx_id else [],
        "tx_id": tx_id,
        "tx_text": tx_text,
        "tx_relationship": "requires_review" if tx_id else "",
    }


def test_build_assigns_only_candidate_usmo_ids_and_blanks_the_rest() -> None:
    rows = [_row("Identify a network switch."), _row("Explain a routing table.")]
    built = build_k12_rows(
        rows,
        cluster="IT",
        pathway="Networking",
        usmo_ids={"identify a network switch.": "USMO-AAAAAA"},
    )
    assert built.rows[0]["usmo_id"] == "USMO-AAAAAA"
    assert built.rows[1]["usmo_id"] == ""
    assert any("left blank" in w for w in built.warnings)


def test_build_never_mints_a_usmo_id_when_no_candidates_are_given() -> None:
    built = build_k12_rows([_row("Identify a network switch.")], cluster="IT", pathway="Networking")
    assert built.rows[0]["usmo_id"] == ""
    assert built.warnings


def test_build_numbers_course_ids_and_keeps_the_national_cluster_and_pathway() -> None:
    rows = [_row("Identify a switch."), _row("Explain a router.")]
    built = build_k12_rows(
        rows, cluster="IT", pathway="Networking", cluster_code="ITC", pathway_code="NET"
    )
    assert [r["course_id_national"] for r in built.rows] == ["K12-ITC-NET-001", "K12-ITC-NET-002"]
    assert built.rows[0]["national_cluster"] == "IT"
    assert built.rows[0]["national_pathway"] == "Networking"
    assert built.rows[0]["competency_domain"] == "Networking"
    assert built.rows[0]["national_skill_statement"] == "Identify a switch."


def test_build_drops_blank_usmo_and_blanks_every_uri() -> None:
    rows = [
        {"k12_subject": "X", "usmo": "  ", "refs": []},
        {
            "k12_subject": "X",
            "usmo": "Identify a switch",
            "refs": ["TX1"],
            "tx_id": "TX-1",
            "tx_text": "Identify a switch.",
            "tx_relationship": "requires_review",
            "tx_uri": "https://should.not/keep",
            "cert__set1_id": "C-1",
            "cert__set1_text": "Objective one.",
            "cert__set1_uri": "https://cert.example/keep-out",
        },
    ]
    built = build_k12_rows(rows, cluster="IT", pathway="N")
    assert len(built.rows) == 1
    fields = built.rows[0]["k12_fields"]
    assert fields["tx_uri"] == ""
    assert fields["tx_id"] == "TX-1"
    assert built.rows[0]["certificates"] == {
        "cert__set1": {"id": "C-1", "text": "Objective one.", "uri": ""}
    }
    assert any("blank USMO" in w for w in built.warnings)


def test_build_clears_a_lone_id_or_text() -> None:
    rows = [{"k12_subject": "X", "usmo": "Identify a switch.", "tx_id": "TX-1", "tx_text": ""}]
    built = build_k12_rows(rows, cluster="IT", pathway="N")
    assert built.rows[0]["k12_fields"]["tx_id"] == ""
    assert built.rows[0]["k12_fields"]["tx_text"] == ""


def test_build_fills_objectives_from_usmo_when_none_are_given() -> None:
    built = build_k12_rows([_row("Identify a switch")], cluster="IT", pathway="N")
    assert built.rows[0]["usmo_objectives"] == ["Identify a switch."]


def test_source_disposition_counts_linked_unprocessed_and_excluded() -> None:
    rows = [_row("Identify a switch.", tx_id="TX-1", tx_text="Identify a switch.")]
    items = [
        _item("TX-1", "Identify a switch."),
        _item("TX-2", "Describe a router in detail for the learner.", "core"),
        _item("TX-3", "Support material.", "supporting"),
    ]
    counts = source_disposition(rows, "tx", items)
    assert counts["linked"] == 1
    assert counts["requiring_review"] == 1
    assert counts["unprocessed"] == 1
    assert counts["excluded"] == 1


def test_source_disposition_verifies_direct_only_with_full_evidence() -> None:
    evidence = {
        "competency_aligned": True,
        "action_aligned": True,
        "demand_aligned": True,
        "scope_aligned": True,
        "rationale": "Same skill and demand.",
        "source_id": "TX-1",
    }
    rows = [
        {
            "usmo": "Identify a switch.",
            "tx_id": "TX-1",
            "tx_text": "Identify a switch.",
            "tx_relationship": "direct",
            "tx_alignment": evidence,
        }
    ]
    counts = source_disposition(rows, "tx", [_item("TX-1", "Identify a switch.")])
    assert counts["verified_direct"] == 1

    rows[0]["tx_alignment"] = {"rationale": "no flags"}
    counts = source_disposition(rows, "tx", [_item("TX-1", "Identify a switch.")])
    assert counts["verified_direct"] == 0
    assert counts["requiring_review"] == 1


def test_generation_errors_reports_unread_and_no_match_sources() -> None:
    extracts = [_extract("texas", [_item("TX-1", "Identify a switch.")])]
    rows = [_row("Explain a router.")]
    errors = generation_errors(LINKS, extracts, None, rows)
    kinds = {(e["source"], e["kind"]) for e in errors}
    assert ("california", "not_read") in kinds
    assert ("texas", "no_match") in kinds


def test_generation_errors_reports_parent_only_and_unreadable() -> None:
    extracts = [
        {"source_key": "texas", "status": "ok", "items": [], "notes": "Parent or summary only"},
        {"source_key": "california", "status": "failed", "items": [], "notes": "HTTP 404"},
    ]
    errors = {e["source"]: e["kind"] for e in generation_errors(LINKS, extracts, None, [])}
    assert errors == {"texas": "parent_only", "california": "unreadable"}


def test_generation_errors_skips_sources_without_a_link() -> None:
    errors = generation_errors({}, [], None, [])
    assert errors == []


def test_completion_summary_counts_usmos_and_lists_gaps() -> None:
    rows = [_row("Identify a switch.", tx_id="TX-1", tx_text="Identify a switch.")]
    extracts = [
        _extract(
            "texas",
            [
                _item("TX-1", "Identify a switch."),
                _item("TX-2", "Describe a router in detail for the learner."),
            ],
        )
    ]
    summary = completion_summary(LINKS, extracts, None, rows)
    assert summary["kind"] == "summary"
    assert summary["message"].startswith("1 USMO.")
    assert "unprocessed applicable" in summary["message"]
    assert "SME review is still required" in summary["message"]


def test_completion_summary_flags_review_even_when_every_item_is_linked() -> None:
    rows = [_row("Identify a switch.", tx_id="TX-1", tx_text="Identify a switch.")]
    extracts = [_extract("texas", [_item("TX-1", "Identify a switch.")])]
    summary = completion_summary({"texas": LINKS["texas"]}, extracts, None, rows)
    assert summary["message"].startswith("1 USMO.")
    assert "1 requiring review" in summary["message"]
    assert "Unresolved:" in summary["message"]
    assert "Every extracted item is on a USMO" not in summary["message"]
