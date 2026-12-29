"""CRE template trust anchors. No column data belongs in this module."""

from __future__ import annotations

from types import MappingProxyType
from typing import Final

CRE_DEFAULT_PROFILE_ID: Final = "CRE_USMO"
CRE_DEFAULT_PROFILE_VERSION: Final = 1

# Expected SHA-256 per bundled template file. A profile's template_sha256 must
# equal the anchor for its template_filename. Never auto-updated.
CRE_TEMPLATE_SHA256_BY_FILENAME: Final = MappingProxyType(
    {
        "CRE_USMO_Template_v1.xlsx": (
            "dab6da42782a85a2b0f44dfc9d9ed343f330be940f8c9b87ddbc4170c4733472"
        ),
    }
)
