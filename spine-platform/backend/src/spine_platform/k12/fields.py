"""K-12 row fields for the MCP read and write paths.

Port of the reference rules (unpack_batch.py, generation/k12.py, generation/credential_sets.py):
- Server provenance (source_evidence, generated_fingerprint, alignment_locked, *_alignment) is read
  but never written. An echo of it is ignored, and the stored copy stays.
- Flat certificate keys (cert__<key>_id / _text / _uri) are stored in the certificates column.
  cert__<key>_relationship stays in k12_fields.
- Unknown field names are refused.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from spine_platform.k12.constants import FLAT_PREFIX
from spine_platform.k12.rows import K12_FIELD_KEYS
from spine_platform.spines.core import CoreError

VALUE_KEYS = ("id", "text", "uri")
CERTIFICATE_KEYS = ("certificate_id", "certificate_text", "certificate_uri")
LEGACY_CERTIFICATE_KEYS = {
    "intuit_pf_id": "certificate_id",
    "intuit_pf_objective": "certificate_text",
    "intuit_pf_uri": "certificate_uri",
}
SERVER_METADATA = frozenset({"source_evidence", "generated_fingerprint", "alignment_locked"})
# The reference also accepts usmo_id (set from the USMO registry); the check keeps it.
WRITABLE_KEYS = frozenset(K12_FIELD_KEYS) | {"usmo_id"}


def is_server_k12_metadata(key: str) -> bool:
    return key in SERVER_METADATA or key.endswith("_alignment")


def _clean(value: Any) -> str:
    return str(value or "").strip()


def parse_flat_key(flat: str) -> tuple[str, str] | None:
    """cert__nccer_id -> ("nccer", "id"); None for any other key."""
    if not flat.startswith(FLAT_PREFIX):
        return None
    body = flat[len(FLAT_PREFIX) :]
    for part in VALUE_KEYS:
        if body.endswith(f"_{part}") and len(body) > len(part) + 1:
            return body[: -len(part) - 1], part
    return None


def is_certificate_relationship(flat: str) -> bool:
    """cert__certb_relationship stays in k12_fields. id, text, and uri do not."""
    suffix = "_relationship"
    return (
        flat.startswith(FLAT_PREFIX)
        and flat.endswith(suffix)
        and len(flat) > len(FLAT_PREFIX) + len(suffix)
    )


def flatten_certificates(certificates: Mapping[str, Any] | None) -> dict[str, str]:
    """{"nccer": {"id": .., "text": ..}} -> {"cert__nccer_id": .., "cert__nccer_text": .., ...}"""
    out: dict[str, str] = {}
    for key, value in (certificates or {}).items():
        if not isinstance(value, Mapping):
            continue
        for part in VALUE_KEYS:
            out[f"{FLAT_PREFIX}{key}_{part}"] = _clean(value.get(part))
    return out


def with_certificate_keys(fields: Mapping[str, Any]) -> dict[str, Any]:
    """k12_fields with legacy intuit_pf_* keys read as certificate_* (new keys win)."""
    out = dict(fields)
    for old, new in LEGACY_CERTIFICATE_KEYS.items():
        if old in out:
            value = out.pop(old)
            if not out.get(new):
                out[new] = value
    return out


def row_fields(
    k12: Mapping[str, Any] | None, certificates: Mapping[str, Any] | None
) -> dict[str, Any]:
    """k12_fields with the certificate values flattened in (cert__<key>_id / _text / _uri)."""
    return {**with_certificate_keys(k12 or {}), **flatten_certificates(certificates)}


def split_certificates(fields: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """(k12_fields without certificate id/text/uri, certificates) from a flat row dict."""
    plain: dict[str, Any] = {}
    certificates: dict[str, Any] = {}
    for name, value in fields.items():
        if name in CERTIFICATE_KEYS:
            continue
        if name.startswith(FLAT_PREFIX) and name.endswith("_relationship"):
            plain[name] = value
            continue
        parsed = parse_flat_key(name)
        if parsed:
            certificates.setdefault(parsed[0], {"id": "", "text": "", "uri": ""})[parsed[1]] = (
                _clean(value)
            )
            continue
        if name.startswith(FLAT_PREFIX):
            continue
        plain[name] = value
    return plain, {k: v for k, v in certificates.items() if any(v.values())}


def merge_k12(
    existing: Mapping[str, Any] | None, incoming: Any
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Resolve a k12_fields write against the stored row. Returns (k12_fields, certificates)."""
    if not isinstance(incoming, Mapping):
        raise CoreError(422, "VALIDATION_FAILED", "k12_fields must be an object")
    stored = dict(existing or {})
    preserved = {str(k): v for k, v in stored.items() if is_server_k12_metadata(str(k))}
    writable = {k: v for k, v in incoming.items() if not is_server_k12_metadata(str(k))}
    sent = {str(k) for k in writable}
    kept_relationships = {
        str(k): v
        for k, v in stored.items()
        if is_certificate_relationship(str(k)) and str(k) not in sent
    }
    unknown = sorted(
        str(k)
        for k in writable
        if str(k) not in WRITABLE_KEYS
        and parse_flat_key(str(k)) is None
        and not is_certificate_relationship(str(k))
    )
    if unknown:
        raise CoreError(422, "VALIDATION_FAILED", f"Unknown K12 field(s): {', '.join(unknown)}")
    flat = {str(k): "" if v is None else str(v) for k, v in writable.items()}
    plain, certificates = split_certificates(flat)
    if "source_evidence" not in writable and stored.get("source_evidence"):
        plain["source_evidence"] = stored["source_evidence"]
    if preserved or kept_relationships:
        plain = {**plain, **kept_relationships, **preserved}
    return plain, certificates


def clean_usmo(value: Any) -> list[str] | None:
    if value is None:
        return None
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return value or None
    raise CoreError(422, "VALIDATION_FAILED", "usmo_objectives must be a list of strings")


def resolve_row(item: Mapping[str, Any], existing: Mapping[str, Any] | None) -> dict[str, Any]:
    """The final K-12 column values for one written row.

    A row without k12_fields keeps its stored value, as the reference does. A new row starts
    empty (existing is None).
    """
    stored_k12 = (existing or {}).get("k12_fields")
    stored_certs = (existing or {}).get("certificates") or {}
    stored_usmo = (existing or {}).get("usmo_objectives")
    k12, certificates = stored_k12, stored_certs
    if item.get("k12_fields") is not None:
        k12, certificates = merge_k12(stored_k12, item["k12_fields"])
    usmo = clean_usmo(item["usmo_objectives"]) if "usmo_objectives" in item else stored_usmo
    return {"k12_fields": k12, "certificates": certificates, "usmo_objectives": usmo}


def public_k12(
    k12: Mapping[str, Any] | None, certificates: Mapping[str, Any] | None
) -> dict[str, Any] | None:
    """The k12_fields a read returns: flattened, with server provenance left out."""
    has_k12 = k12 is not None or bool(certificates)
    if not has_k12:
        return None
    return {
        key: value
        for key, value in row_fields(k12, certificates).items()
        if not is_server_k12_metadata(str(key))
    }
