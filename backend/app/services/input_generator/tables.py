"""Read an uploaded CSV or Excel sheet from memory into (columns, rows) of strings."""

from __future__ import annotations

import csv
import io
from typing import Any

SUPPORTED_SUFFIXES = frozenset({".csv", ".xlsx", ".xlsm"})


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _from_matrix(matrix: list[list[Any]]) -> tuple[list[str], list[dict[str, str]]]:
    if not matrix:
        return [], []
    columns = [_cell(c) for c in matrix[0]]
    while columns and not columns[-1]:
        columns.pop()
    rows: list[dict[str, str]] = []
    for raw in matrix[1:]:
        values = [_cell(v) for v in raw[: len(columns)]]
        values += [""] * (len(columns) - len(values))
        if any(values):
            rows.append(dict(zip(columns, values, strict=True)))
    return columns, rows


def read_table(content: bytes, suffix: str) -> tuple[list[str], list[dict[str, str]]]:
    """Header row and data rows. Excel reads the first sheet only. Nothing touches disk."""
    lowered = suffix.lower()
    if lowered == ".csv":
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("the CSV file must be UTF-8 encoded") from exc
        return _from_matrix(list(csv.reader(io.StringIO(text, newline=""))))
    if lowered in {".xlsx", ".xlsm"}:
        from openpyxl import load_workbook

        try:
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception as exc:  # openpyxl raises several unrelated types for bad files
            raise ValueError("the spreadsheet could not be read") from exc
        try:
            sheet = workbook.worksheets[0]
            return _from_matrix([list(r) for r in sheet.iter_rows(values_only=True)])
        finally:
            workbook.close()
    raise ValueError("unsupported file type; use .csv or .xlsx")
