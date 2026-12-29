"""Input generator core: uploaded sheet + the admin's prompt -> input JSON.

The model is asked for JSON text (no tool calling, so it works with both Bedrock and Ollama).
The reply is checked mechanically: a JSON object, string values, only the requested field names.
No sample, template, or prompt file is bundled; the upload and the prompt drive the result.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any, Final, Protocol

MAX_PROMPT_CHARS: Final[int] = 20000
MAX_UPLOAD_BYTES: Final[int] = 5 * 1024 * 1024
MAX_SHEET_ROWS: Final[int] = 200


class TextProvider(Protocol):
    name: str

    def complete(self, *, system: str, user: str) -> str: ...


class DeriveError(ValueError):
    """Bad input or an unusable model reply. The message is safe to show to the admin."""


SYSTEM_PROMPT: Final[
    str
] = """You read an uploaded spreadsheet and answer the admin's prompt about it.
Reply with one JSON object only, no prose, in this shape:
{"fields": [{"field": "<name>", "value": "<string>", "description": "<string>"}],
 "notes": "<string>"}
- Return one entry per field asked for (the listed fields when a list is given).
- Each field is an input that would be given to produce the sheet, not a summary
  of the sheet's content.
- Take values from the spreadsheet. Never invent URLs, IDs or names.
- Fill a field only when a specific column, column header or ID pattern of the
  sheet supplies it. Otherwise leave the value empty.
- The per-row values (objective IDs, statements, subjects, and matched standard
  IDs and texts) are outputs of the generator, never inputs.
- Never fill a field by copying or summarising other content of the sheet.
- A constraints field states general, reusable rules the sheet follows, not
  row-by-row gaps.
- If a field's meaning is unclear and the sheet does not contain its value, leave
  it empty and say so in notes.
- Put anything you had to assume in notes."""


def parse_field_spec(text: str | None) -> tuple[list[str], dict[str, str]]:
    """Field names and optional meanings, order kept, no repeats.

    Accepts a JSON array, a JSON object ({"name": "meaning"}), or comma / new-line separated text
    where an entry may be written "name: meaning".
    """
    if text is None or not text.strip():
        return [], {}
    pairs: list[tuple[str, str]] = []
    stripped = text.strip()
    loaded: object = None
    if stripped[:1] in "[{":
        try:
            loaded = json.loads(stripped)
        except json.JSONDecodeError:
            loaded = None
    if isinstance(loaded, dict):
        pairs = [(str(k), str(v)) for k, v in loaded.items()]
    elif isinstance(loaded, list):
        pairs = [(str(item), "") for item in loaded]
    else:
        for entry in re.split(r"[,\n]", stripped):
            name, _, note = entry.partition(":")
            pairs.append((name, note))
    names: list[str] = []
    notes: dict[str, str] = {}
    for raw_name, raw_note in pairs:
        name = raw_name.strip().strip('"').strip()
        if name and name not in names:
            names.append(name)
            if raw_note.strip():
                notes[name] = raw_note.strip()
    return names, notes


def build_user_message(
    *,
    prompt: str,
    file_name: str,
    columns: list[str],
    rows: list[dict[str, str]],
    fields: list[str],
    field_notes: dict[str, str],
) -> str:
    parts = [
        "## Prompt",
        prompt,
        "",
        f"## The uploaded file ({file_name}, {len(rows)} rows)",
        "Columns: " + " | ".join(columns),
        json.dumps(rows, ensure_ascii=False, indent=1),
    ]
    if fields:
        parts.append("\n## Fields to return (exactly these names, in this order, and no others)")
        parts += [
            f"- {name}: {field_notes[name]}" if name in field_notes else f"- {name}"
            for name in fields
        ]
    return "\n".join(parts)


def parse_reply(text: str) -> dict[str, Any]:
    """Extract the JSON object from a model reply. Fences and surrounding prose are allowed."""
    body = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", body, re.DOTALL)
    if fence:
        body = fence.group(1).strip()
    start, end = body.find("{"), body.rfind("}")
    if start == -1 or end <= start:
        raise DeriveError("the model reply contained no JSON object")
    try:
        data = json.loads(body[start : end + 1])
    except json.JSONDecodeError as exc:
        raise DeriveError("the model reply was not valid JSON") from exc
    if not isinstance(data, dict):
        raise DeriveError("the model reply was not a JSON object")
    return data


def derive_from_prompt(
    *,
    provider: TextProvider,
    file_name: str,
    columns: list[str],
    rows: list[dict[str, str]],
    prompt: str,
    fields: list[str] | None = None,
    field_notes: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Return the input JSON. fields, when given, fixes the keys and their order."""
    task = prompt.strip()
    if not task:
        raise DeriveError("write a prompt")
    if len(task) > MAX_PROMPT_CHARS:
        raise DeriveError("the prompt is too long")
    if not columns or not rows:
        raise DeriveError(f"{file_name} has no rows to read")

    names = list(fields or [])
    notes = dict(field_notes or {})
    sample = rows[:MAX_SHEET_ROWS]
    reply = provider.complete(
        system=SYSTEM_PROMPT,
        user=build_user_message(
            prompt=task,
            file_name=file_name,
            columns=columns,
            rows=sample,
            fields=names,
            field_notes=notes,
        ),
    )
    data = parse_reply(reply)

    answered: dict[str, dict[str, Any]] = {}
    raw_fields = data.get("fields", [])
    if not isinstance(raw_fields, list):
        raise DeriveError("the model reply had no fields list")
    for item in raw_fields:
        if not isinstance(item, dict):
            continue
        name = str(item.get("field", "")).strip()
        if name and name not in answered:
            answered[name] = item
    wanted = names or list(answered)
    values = {n: str(answered.get(n, {}).get("value") or "").strip() for n in wanted}
    descriptions = {n: str(answered.get(n, {}).get("description") or "").strip() for n in wanted}
    return {
        "input": values,
        "field_descriptions": descriptions,
        "notes": str(data.get("notes") or "").strip(),
        "empty_fields": [n for n, v in values.items() if not v],
        "ignored_fields": [n for n in answered if n not in values],
        "metadata": {
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "provider": provider.name,
            "rows_sent": len(sample),
        },
    }
