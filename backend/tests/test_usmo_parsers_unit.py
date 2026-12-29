"""Unit tests for the import format parser and the USMO and catalog rules. No database.

All fixtures are synthetic and labelled as test fixtures. They are not authoritative data.
"""

from __future__ import annotations

import pytest

from app.services.catalog.parsers import ImportFormatError, parse_records
from app.services.crosswalk import crosswalk_enabled


def test_csv_fixture_parses_and_keeps_ids_as_supplied() -> None:
    # TEST FIXTURE (synthetic)
    text = "usmo_id,title,description\nTEST-USMO-1,Test entry,Synthetic\n"
    records = parse_records("csv", text, key_field="usmo_id", optional_fields=("description",))
    assert [r.key for r in records] == ["TEST-USMO-1"]
    assert records[0].extra == {"description": "Synthetic"}


def test_jsonl_fixture_parses() -> None:
    # TEST FIXTURE (synthetic)
    text = '{"external_id": "TEST-ITEM-1", "title": "Test item", "uri": "https://example.test/1"}\n'
    records = parse_records("jsonl", text, key_field="external_id", optional_fields=("uri",))
    assert records[0].extra["uri"] == "https://example.test/1"


def test_missing_key_is_rejected_never_generated() -> None:
    text = "external_id,title\n,No key here\n"
    with pytest.raises(ImportFormatError, match="external_id is required"):
        parse_records("csv", text, key_field="external_id")


def test_duplicate_key_in_file_is_rejected() -> None:
    text = "external_id,title\nTEST-1,a\nTEST-1,b\n"
    with pytest.raises(ImportFormatError, match="duplicate"):
        parse_records("csv", text, key_field="external_id")


def test_non_http_uri_is_rejected() -> None:
    text = '{"external_id": "TEST-1", "title": "t", "uri": "javascript:alert(1)"}\n'
    with pytest.raises(ImportFormatError, match="http or https"):
        parse_records("jsonl", text, key_field="external_id", optional_fields=("uri",))


def test_unknown_format_and_missing_header_are_rejected() -> None:
    with pytest.raises(ImportFormatError, match="unsupported format"):
        parse_records("xlsx", "x", key_field="external_id")
    with pytest.raises(ImportFormatError, match="header is missing"):
        parse_records("csv", "other,cols\n1,2\n", key_field="external_id")


def test_crosswalk_is_disabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    monkeypatch.delenv("CROSSWALK_ENABLED", raising=False)
    get_settings.cache_clear()
    assert crosswalk_enabled() is False
    monkeypatch.setenv("CROSSWALK_ENABLED", "true")
    get_settings.cache_clear()
    assert crosswalk_enabled() is True
    get_settings.cache_clear()
