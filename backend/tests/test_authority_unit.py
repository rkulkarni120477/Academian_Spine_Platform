"""USMO, concept, alignment and taxonomy rules. No database.

All identifiers, subjects and catalog items here are SYNTHETIC FIXTURES, labelled as such.
The application ships no authoritative USMO, catalog or taxonomy data.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

from app.db.models import MembershipRole
from app.export.cre.profile import load_export_profile
from app.export.cre.resolve import (
    BLOCK_CATALOG_NOT_ACTIVE,
    BLOCK_CONCEPT_NOT_APPROVED,
    BLOCK_CONCEPT_NOT_RESOLVED,
    BLOCK_DUPLICATE_USMO,
    BLOCK_NO_VALUES,
    BLOCK_SUBJECT_INVALID,
    BLOCK_SUBJECT_MISSING,
    WARN_ALIGNMENT_NOT_APPROVED,
    WARN_CATALOG_KEY_NOT_IN_PROFILE,
    AlignmentInput,
    AuthorityEntry,
    ConceptInput,
    ReferenceData,
    resolve_rows,
)
from app.services.catalog.parsers import ImportFormatError, parse_records
from app.services.export.cre import CRE_PROFILE_ID, CRE_PROFILE_VERSION
from app.services.usmo import concepts as authority
from app.services.usmo.models import UsmoEntry

FIXTURE_CATALOG_KEY = "ADVANCE_CTE"  # a real profile destination; the item data is synthetic


def _profile():
    return load_export_profile(CRE_PROFILE_ID, CRE_PROFILE_VERSION)


def _ref(**overrides) -> ReferenceData:
    base = {
        "subject_names": {"FIXTURE_SUBJECT": "Fixture Subject"},
        "active_catalog_keys": frozenset({FIXTURE_CATALOG_KEY}),
    }
    return ReferenceData(**(base | overrides))


def _row() -> dict[str, str]:
    return {"national_cluster": "Fixture cluster", "national_pathway": "Fixture pathway"}


def _alignment(**kwargs) -> AlignmentInput:
    base = {
        "status": "APPROVED",
        "catalog_key": FIXTURE_CATALOG_KEY,
        "catalog_version_status": "ACTIVE",
        "external_id": "FIXTURE-STD-1",
        "title": "Fixture standard text",
        "uri": "https://example.invalid/fixture-standard-1",
    }
    return AlignmentInput(**(base | kwargs))


def _concept(**kwargs) -> ConceptInput:
    base = {
        "concept_id": uuid.uuid4(),
        "status": "APPROVED",
        "spine_row": _row(),
        "usmo": AuthorityEntry("FIXTURE-USMO-1", "Fixture USMO text", "FIXTURE_SUBJECT"),
        "alignments": (),
    }
    return ConceptInput(**(base | kwargs))


def _codes(items: list[dict]) -> set[str]:
    return {item["code"] for item in items}


def test_approved_concept_resolves_authority_values() -> None:
    concept = _concept(alignments=(_alignment(),))
    result = resolve_rows(_profile(), [concept], _ref())
    assert result.blocking == []
    assert len(result.rows) == 1
    values = result.rows[0].values
    assert values["CORE_K12.k12_cluster"] == "Fixture cluster"
    assert values["CORE_K12.k12_subject"] == "Fixture Subject"
    assert values["USMO.usmo_id"] == "FIXTURE-USMO-1"
    assert values["USMO.usmo_text"] == "Fixture USMO text"
    assert "FIXTURE-STD-1" in values[f"{_group_key()}.id"]


def _group_key() -> str:
    return _profile().group_for_catalog_key(FIXTURE_CATALOG_KEY).group_key


def test_proposed_concept_blocks() -> None:
    result = resolve_rows(_profile(), [_concept(status="PROPOSED")], _ref())
    assert BLOCK_CONCEPT_NOT_APPROVED in _codes(result.blocking)
    assert result.rows == []


def test_rejected_concept_is_skipped_and_leaves_no_values() -> None:
    result = resolve_rows(_profile(), [_concept(status="REJECTED")], _ref())
    assert result.rows == []
    assert _codes(result.blocking) == {BLOCK_NO_VALUES}


def test_concept_without_usmo_entry_blocks() -> None:
    result = resolve_rows(_profile(), [_concept(usmo=None)], _ref())
    assert BLOCK_CONCEPT_NOT_RESOLVED in _codes(result.blocking)


@pytest.mark.parametrize(
    ("subject", "code"),
    [(None, BLOCK_SUBJECT_MISSING), ("UNKNOWN_SUBJECT", BLOCK_SUBJECT_INVALID)],
)
def test_missing_or_inactive_subject_blocks(subject: str | None, code: str) -> None:
    concept = _concept(usmo=AuthorityEntry("FIXTURE-USMO-1", "Fixture", subject))
    result = resolve_rows(_profile(), [concept], _ref())
    assert code in _codes(result.blocking)
    assert result.rows == []


def test_same_usmo_on_two_concepts_blocks() -> None:
    first, second = _concept(), _concept()
    result = resolve_rows(_profile(), [first, second], _ref())
    assert BLOCK_DUPLICATE_USMO in _codes(result.blocking)


def test_proposed_alignment_is_excluded_with_warning() -> None:
    concept = _concept(alignments=(_alignment(status="PROPOSED"),))
    result = resolve_rows(_profile(), [concept], _ref())
    assert result.blocking == []
    assert WARN_ALIGNMENT_NOT_APPROVED in {w["code"] for w in result.warnings}
    assert f"{_group_key()}.id" not in result.rows[0].values


def test_rejected_alignment_is_skipped_silently() -> None:
    concept = _concept(alignments=(_alignment(status="REJECTED"),))
    result = resolve_rows(_profile(), [concept], _ref())
    assert result.blocking == []
    assert f"{_group_key()}.id" not in result.rows[0].values


@pytest.mark.parametrize("version_status", ["DRAFT", "RETIRED"])
def test_approved_alignment_pinned_to_inactive_catalog_version_blocks(version_status: str) -> None:
    concept = _concept(alignments=(_alignment(catalog_version_status=version_status),))
    result = resolve_rows(_profile(), [concept], _ref())
    assert BLOCK_CATALOG_NOT_ACTIVE in _codes(result.blocking)


def test_alignment_to_unknown_catalog_key_is_warned_not_exported() -> None:
    concept = _concept(alignments=(_alignment(catalog_key="NOT_IN_PROFILE"),))
    result = resolve_rows(_profile(), [concept], _ref())
    assert WARN_CATALOG_KEY_NOT_IN_PROFILE in {w["code"] for w in result.warnings}
    assert result.blocking == []


def test_no_approved_concept_yields_no_values_block() -> None:
    result = resolve_rows(_profile(), [], _ref())
    assert _codes(result.blocking) == {BLOCK_NO_VALUES}


def test_decisions_are_human_only_and_one_way() -> None:
    reviewer = SimpleNamespace(membership=SimpleNamespace(role=MembershipRole.SME_REVIEWER))
    creator = SimpleNamespace(membership=SimpleNamespace(role=MembershipRole.CREATOR))
    authority._require(reviewer, authority.REVIEWER_ROLES)  # type: ignore[arg-type]
    with pytest.raises(authority.AuthorityForbidden):
        authority._require(creator, authority.REVIEWER_ROLES)  # type: ignore[arg-type]
    assert authority._decide("PROPOSED", "APPROVE") == "APPROVED"
    assert authority._decide("PROPOSED", "REJECT") == "REJECTED"
    for final in ("APPROVED", "REJECTED"):
        with pytest.raises(authority.AuthorityError):
            authority._decide(final, "APPROVE")


def test_usmo_import_format_rejects_missing_key_and_duplicates() -> None:
    # SYNTHETIC FIXTURE rows only.
    good = "usmo_id,title,k12_subject_code\nFIXTURE-USMO-1,Fixture text,FIXTURE_SUBJECT\n"
    records = parse_records("csv", good, key_field="usmo_id", optional_fields=("k12_subject_code",))
    assert records[0].extra["k12_subject_code"] == "FIXTURE_SUBJECT"
    with pytest.raises(ImportFormatError):
        parse_records("csv", "usmo_id,title\n,Fixture\n", key_field="usmo_id")
    with pytest.raises(ImportFormatError):
        parse_records("csv", "usmo_id,title\nX,a\nX,b\n", key_field="usmo_id")


def test_usmo_entry_model_has_subject_column() -> None:
    assert "k12_subject_code" in UsmoEntry.__table__.columns
