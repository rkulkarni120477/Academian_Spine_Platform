"""Spreadsheet cell sanitization for CSV and XLSX export (ported from the reference)."""

from __future__ import annotations

_FORMULA_PREFIXES = frozenset({"=", "+", "-", "@"})


def export_safe_cell(value: object | None) -> str:
    """Return a literal cell string. Values starting with = + - @ get a leading quote,
    so spreadsheet apps read them as text, not formulas. None becomes an empty string."""
    if value is None:
        return ""
    text = value if isinstance(value, str) else str(value)
    if text and text[0] in _FORMULA_PREFIXES:
        return f"'{text}"
    return text
