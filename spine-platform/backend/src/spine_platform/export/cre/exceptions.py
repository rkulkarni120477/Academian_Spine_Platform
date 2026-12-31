"""CRE Export Profile / template contract errors."""

from __future__ import annotations

from typing import Any

CRE_TEMPLATE_SHA_MISMATCH = "CRE_TEMPLATE_SHA_MISMATCH"
CRE_TEMPLATE_STRUCTURE_INVALID = "CRE_TEMPLATE_STRUCTURE_INVALID"
CRE_PROFILE_INVALID = "CRE_PROFILE_INVALID"
CRE_PROFILE_DUPLICATE_CATALOG_KEY = "CRE_PROFILE_DUPLICATE_CATALOG_KEY"
CRE_PROFILE_TEMPLATE_MISMATCH = "CRE_PROFILE_TEMPLATE_MISMATCH"
CRE_PROFILE_UNKNOWN = "CRE_PROFILE_UNKNOWN"


class CreTemplateContractError(Exception):
    """Export Profile or template violates the CRE contract."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        self.code = code
        self.message = message
        self.details = details
        super().__init__(f"{code}: {message}")
