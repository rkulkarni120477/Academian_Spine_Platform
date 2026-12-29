"""Source tables and note phrases for the K-12 profile (``k12-usmo-v2``)."""

from __future__ import annotations

# (source key, ref prefix column, display label, URI label). Advance CTE is shared by every copy.
STANDARD_SOURCES: tuple[tuple[str, str, str, str], ...] = (
    ("advance_cte", "advance_cte", "Advance CTE", "Advance CTE URI"),
    ("california", "ca", "CA", "CA Standard URI"),
    ("colorado", "co", "CO", "CO Standard URI"),
    ("florida", "fl", "FL", "FL Standard URI"),
    ("indiana", "in", "IN", "IN Standard URI"),
    ("ohio", "oh", "OH", "OH Standard URI"),
    ("texas", "tx", "TX", "TX Standard URI"),
)

SOURCE_REF_CODES: dict[str, str] = {
    "advance_cte": "ADV",
    "california": "CA",
    "colorado": "CO",
    "florida": "FL",
    "indiana": "IN",
    "ohio": "OH",
    "texas": "TX",
}

CERTIFICATE_REF_CODE = "CERT"
FLAT_PREFIX = "cert__"

# Extract notes use these phrases when the page has no child competencies.
PARENT_ONLY_NOTE = "Parent or summary only"
TOPIC_ONLY_NOTE = "Topic list only"
