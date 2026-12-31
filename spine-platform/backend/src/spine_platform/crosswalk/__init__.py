"""Standards crosswalk (P8). Ships DISABLED (decision 8). Routes answer 404 unless enabled."""

from __future__ import annotations

import os

_TRUTHY = frozenset({"1", "true", "yes", "on"})


def crosswalk_enabled() -> bool:
    return os.environ.get("SPINE_CROSSWALK_ENABLED", "").strip().lower() in _TRUTHY


__all__ = ["crosswalk_enabled"]
