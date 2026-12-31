"""Prompt text files for the K-12 model calls. Loaded once and cached."""

from __future__ import annotations

from functools import cache
from pathlib import Path

_DIR = Path(__file__).resolve().parent / "prompts"


@cache
def load_prompt(name: str) -> str:
    """Text of ``prompts/<name>.txt``. Names are fixed in code, never taken from input."""
    return (_DIR / f"{name}.txt").read_text(encoding="utf-8").strip()
