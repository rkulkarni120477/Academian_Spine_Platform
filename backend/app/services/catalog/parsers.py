"""Format parsers for imported reference data (USMO entries and catalog items).

Supported formats are explicit: ``csv`` (with a header row) and ``jsonl`` (one JSON
object per line). The parser never generates identifiers. A record without its key
field is rejected, and so is a duplicate key within one file. Nothing is bundled here:
the operator supplies the file, and the tests use small synthetic fixtures only.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from urllib.parse import urlparse

MAX_IMPORT_BYTES = 1_048_576
SUPPORTED_FORMATS = ("csv", "jsonl")


class ImportFormatError(ValueError):
    """Raised for any file the importer cannot accept. The message is safe to show."""


@dataclass(frozen=True)
class ImportedRecord:
    key: str
    title: str
    extra: dict[str, str] = field(default_factory=dict)


def _clean(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, dict | list):
        raise ImportFormatError("nested values are not allowed")
    return str(value).strip()


def _raw_rows(fmt: str, text: str, required: Sequence[str]) -> list[dict[str, object]]:
    if fmt == "csv":
        reader = csv.DictReader(io.StringIO(text))
        headers = set(reader.fieldnames or [])
        missing = [name for name in required if name not in headers]
        if missing:
            raise ImportFormatError(f"CSV header is missing: {', '.join(missing)}")
        return [dict(row) for row in reader]
    rows: list[dict[str, object]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ImportFormatError(f"line {number}: invalid JSON") from exc
        if not isinstance(obj, dict):
            raise ImportFormatError(f"line {number}: each line must be a JSON object")
        rows.append(obj)
    return rows


def parse_records(
    fmt: str,
    text: str,
    *,
    key_field: str,
    title_field: str = "title",
    optional_fields: Sequence[str] = (),
) -> list[ImportedRecord]:
    """Parse an operator-supplied file into records. Raises ImportFormatError."""
    if fmt not in SUPPORTED_FORMATS:
        raise ImportFormatError("unsupported format; use csv or jsonl")
    if len(text.encode("utf-8")) > MAX_IMPORT_BYTES:
        raise ImportFormatError("file is larger than the 1 MiB import limit")

    rows = _raw_rows(fmt, text, (key_field, title_field))
    seen: set[str] = set()
    records: list[ImportedRecord] = []
    for number, raw in enumerate(rows, start=1):
        key = _clean(raw.get(key_field))
        title = _clean(raw.get(title_field))
        if not key:
            raise ImportFormatError(f"record {number}: {key_field} is required")
        if not title:
            raise ImportFormatError(f"record {number}: {title_field} is required")
        if key in seen:
            raise ImportFormatError(f"record {number}: duplicate {key_field} {key!r}")
        seen.add(key)
        extra: dict[str, str] = {}
        for name in optional_fields:
            value = _clean(raw.get(name))
            if name.endswith("uri") and value:
                scheme = urlparse(value).scheme.lower()
                if scheme not in ("http", "https"):
                    raise ImportFormatError(f"record {number}: {name} must be http or https")
            extra[name] = value
        records.append(ImportedRecord(key=key, title=title, extra=extra))
    if not records:
        raise ImportFormatError("the file contains no records")
    return records
