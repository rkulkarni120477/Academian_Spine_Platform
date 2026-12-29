"""Standards crosswalk (P8). Disabled by default.

The crosswalk ships off. It turns on only when CROSSWALK_ENABLED is set to a true value,
which must wait until candidate data and acceptance criteria are approved
(docs/phase-1-decisions.md). When off, crosswalk routes answer 404.
"""

from __future__ import annotations

from app.core.config import get_settings


def crosswalk_enabled() -> bool:
    return get_settings().crosswalk_enabled
