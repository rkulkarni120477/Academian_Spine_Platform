"""Versioned CRE Export Profile: model, validation, and registry (ADR-CRE-011).

A profile maps logical group fields (``id``, ``text``, ``uri``, ...) to physical
template columns. All positions and headers come from ``profiles/*.json``;
this module only enforces the profile's internal consistency.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from openpyxl.utils import get_column_letter

from spine_platform.export.cre.exceptions import (
    CRE_PROFILE_DUPLICATE_CATALOG_KEY,
    CRE_PROFILE_INVALID,
    CRE_PROFILE_UNKNOWN,
    CreTemplateContractError,
)

PROFILES_DIR = Path(__file__).resolve().parent / "assets"

GROUP_TYPES = frozenset(
    {"CORE_K12", "USMO", "NATIONAL_CTE_FRAMEWORK", "STATE_STANDARD", "INDUSTRY_OR_CREDENTIAL"}
)
COLUMN_ROLES = frozenset(
    {"SPINE_DERIVED", "CONTROLLED_VOCABULARY", "USMO_AUTHORITY", "CATALOG_ALIGNMENT"}
)
HEADER_ANOMALIES = frozenset(
    {
        "TRAILING_SPACE",
        "DOUBLE_SPACE",
        "ZERO_WIDTH_SPACE",
        "DUPLICATE_HEADER",
        "ROLE_LABEL_MISMATCH",
        "ASN_LABEL",
    }
)
CATALOG_KEY_RULES = frozenset({"IDENTITY", "EXPLICIT"})

UNRESOLVED_FIELD = "unresolved"
UNRESOLVED_ROLE = "UNRESOLVED"

# Logical field name -> field_role, per group type. Catalog-bound groups share
# one field vocabulary regardless of state, provider, or position.
CORE_FIELD_ROLES: Mapping[str, Mapping[str, str]] = {
    "CORE_K12": {
        "k12_cluster": "K12_CLUSTER",
        "k12_pathway": "K12_PATHWAY",
        "k12_subject": "K12_SUBJECT",
    },
    "USMO": {"usmo_id": "USMO_ID", "usmo_text": "USMO_TEXT"},
}
CATALOG_FIELD_ROLES: Mapping[str, str] = {
    "id": "STANDARD_ID",
    "text": "STANDARD_TEXT",
    "uri": "STANDARD_URI",
}
# Fields an `unresolved` field may stand in for; `text` is never unresolved.
REPLACEABLE_CATALOG_FIELDS = frozenset({"id", "uri"})
CANDIDATE_ROLES = frozenset(CATALOG_FIELD_ROLES.values())
FIELD_ROLES = frozenset(
    {role for roles in CORE_FIELD_ROLES.values() for role in roles.values()}
    | CANDIDATE_ROLES
    | {UNRESOLVED_ROLE}
)

_KEY_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]*$")
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")

_PROFILE_KEYS = frozenset(
    {
        "profile_id",
        "profile_version",
        "template_filename",
        "template_sha256",
        "sheet_name",
        "header_row",
        "first_data_row",
        "column_count",
        "catalog_key_rule",
        "structure",
        "groups",
    }
)
_STRUCTURE_KEYS = frozenset(
    {
        "sheet_order",
        "freeze_panes",
        "duplicate_highlight_fields",
        "text_format_fields",
        "hidden_sheets",
    }
)
_HIDDEN_SHEET_KEYS = frozenset({"name", "rows", "columns", "semantics"})
_GROUP_KEYS = frozenset(
    {
        "group_key",
        "display_name",
        "group_type",
        "catalog_key",
        "ordinal",
        "jurisdiction",
        "duplicate_ordinal",
        "first_column",
        "last_column",
        "fields",
    }
)
_FIELD_KEYS = frozenset(
    {
        "column_index",
        "column_letter",
        "header",
        "field_role",
        "column_role",
        "requiredness",
        "header_anomalies",
    }
)
_UNRESOLVED_KEYS = frozenset({"candidate_roles", "decision_ref"})


@dataclass(frozen=True)
class LogicalFieldMapping:
    group_key: str
    name: str
    column_index: int
    column_letter: str
    header: str
    field_role: str
    column_role: str
    requiredness: str
    header_anomalies: tuple[str, ...]
    candidate_roles: tuple[str, ...] = ()
    decision_ref: str | None = None

    @property
    def key(self) -> str:
        return f"{self.group_key}.{self.name}"

    @property
    def is_unresolved(self) -> bool:
        return self.field_role == UNRESOLVED_ROLE


@dataclass(frozen=True)
class ProfileGroup:
    group_key: str
    display_name: str
    group_type: str
    catalog_key: str | None
    ordinal: int
    jurisdiction: str | None
    duplicate_ordinal: int | None
    first_column: str
    last_column: str
    fields: tuple[LogicalFieldMapping, ...]

    @property
    def field_names(self) -> tuple[str, ...]:
        return tuple(f.name for f in self.fields)

    def field(self, name: str) -> LogicalFieldMapping | None:
        return next((f for f in self.fields if f.name == name), None)


@dataclass(frozen=True)
class HiddenSheetSpec:
    name: str
    rows: int
    columns: int
    semantics: str


@dataclass(frozen=True)
class StructureSpec:
    sheet_order: tuple[str, ...]
    freeze_panes: str
    duplicate_highlight_fields: tuple[str, ...]
    text_format_fields: tuple[str, ...]
    hidden_sheets: tuple[HiddenSheetSpec, ...]


@dataclass(frozen=True)
class ExportProfile:
    profile_id: str
    profile_version: int
    template_filename: str
    template_sha256: str
    sheet_name: str
    header_row: int
    first_data_row: int
    column_count: int
    catalog_key_rule: str
    structure: StructureSpec
    groups: tuple[ProfileGroup, ...]

    def physical_columns(self) -> tuple[LogicalFieldMapping, ...]:
        """Every field mapping, ordered by physical column index."""
        return tuple(
            sorted((f for g in self.groups for f in g.fields), key=lambda f: f.column_index)
        )

    def group(self, group_key: str) -> ProfileGroup | None:
        return next((g for g in self.groups if g.group_key == group_key), None)

    def group_for_catalog_key(self, catalog_key: str) -> ProfileGroup | None:
        """The single group bound to ``catalog_key`` in this version, or None."""
        matches = [
            g for g in self.groups if g.catalog_key is not None and g.catalog_key == catalog_key
        ]
        if len(matches) > 1:
            raise CreTemplateContractError(
                CRE_PROFILE_DUPLICATE_CATALOG_KEY,
                f"catalog_key {catalog_key!r} is bound to more than one group",
            )
        return matches[0] if matches else None

    def resolve_field(self, ref: str) -> LogicalFieldMapping:
        """Resolve a ``<group_key>.<field>`` reference."""
        group_key, _, name = ref.partition(".")
        group = self.group(group_key)
        mapping = group.field(name) if group else None
        if mapping is None:
            raise CreTemplateContractError(
                CRE_PROFILE_INVALID, f"field reference {ref!r} does not resolve"
            )
        return mapping


def _invalid(message: str, **details: Any) -> CreTemplateContractError:
    return CreTemplateContractError(CRE_PROFILE_INVALID, message, details or None)


def _require_keys(obj: Any, allowed: frozenset[str], required: frozenset[str], where: str) -> None:
    if not isinstance(obj, Mapping):
        raise _invalid(f"{where} must be an object")
    missing = sorted(required - obj.keys())
    if missing:
        raise _invalid(f"{where} is missing keys {missing}")
    unknown = sorted(set(obj.keys()) - allowed)
    if unknown:
        raise _invalid(f"{where} has unknown keys {unknown}")


def _int(value: Any, where: str, *, minimum: int = 1) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise _invalid(f"{where} must be an integer >= {minimum}")
    return value


def _str(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value:
        raise _invalid(f"{where} must be a non-empty string")
    return value


def _str_list(value: Any, where: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise _invalid(f"{where} must be a list of non-empty strings")
    return tuple(value)


def _parse_field(group_key: str, group_type: str, name: str, raw: Any) -> LogicalFieldMapping:
    where = f"{group_key}.{name}"
    is_unresolved = name == UNRESOLVED_FIELD
    allowed = _FIELD_KEYS | (_UNRESOLVED_KEYS if is_unresolved else frozenset())
    required = _FIELD_KEYS | (_UNRESOLVED_KEYS if is_unresolved else frozenset())
    _require_keys(raw, allowed, required, where)

    column_index = _int(raw["column_index"], f"{where}.column_index")
    column_letter = _str(raw["column_letter"], f"{where}.column_letter")
    if column_letter != get_column_letter(column_index):
        raise _invalid(f"{where}: column_letter does not match column_index")
    header = raw["header"]
    if not isinstance(header, str) or not header.strip():
        raise _invalid(f"{where}.header must be a non-blank string")

    field_role = _str(raw["field_role"], f"{where}.field_role")
    if field_role not in FIELD_ROLES:
        raise _invalid(f"{where}: unknown field_role {field_role!r}")
    if group_type in CORE_FIELD_ROLES:
        expected_role = CORE_FIELD_ROLES[group_type].get(name)
    elif is_unresolved:
        expected_role = UNRESOLVED_ROLE
    else:
        expected_role = CATALOG_FIELD_ROLES.get(name)
    if expected_role is None:
        raise _invalid(f"{where}: field name not allowed for group type {group_type}")
    if field_role != expected_role:
        raise _invalid(f"{where}: field_role must be {expected_role}")

    column_role = _str(raw["column_role"], f"{where}.column_role")
    if column_role not in COLUMN_ROLES:
        raise _invalid(f"{where}: unknown column_role {column_role!r}")
    requiredness = _str(raw["requiredness"], f"{where}.requiredness")
    anomalies = _str_list(raw["header_anomalies"], f"{where}.header_anomalies")
    unknown_anomalies = sorted(set(anomalies) - HEADER_ANOMALIES)
    if unknown_anomalies:
        raise _invalid(f"{where}: unknown header_anomalies {unknown_anomalies}")

    candidate_roles: tuple[str, ...] = ()
    decision_ref: str | None = None
    if is_unresolved:
        candidate_roles = _str_list(raw["candidate_roles"], f"{where}.candidate_roles")
        if (
            not candidate_roles
            or len(set(candidate_roles)) != len(candidate_roles)
            or not set(candidate_roles) <= CANDIDATE_ROLES
        ):
            raise _invalid(
                f"{where}: candidate_roles must be distinct roles from {sorted(CANDIDATE_ROLES)}"
            )
        decision_ref = _str(raw["decision_ref"], f"{where}.decision_ref")

    return LogicalFieldMapping(
        group_key=group_key,
        name=name,
        column_index=column_index,
        column_letter=column_letter,
        header=header,
        field_role=field_role,
        column_role=column_role,
        requiredness=requiredness,
        header_anomalies=anomalies,
        candidate_roles=candidate_roles,
        decision_ref=decision_ref,
    )


def _check_field_set(group: ProfileGroup) -> None:
    names = set(group.field_names)
    if group.group_type in CORE_FIELD_ROLES:
        expected = set(CORE_FIELD_ROLES[group.group_type])
        if names != expected:
            raise _invalid(f"{group.group_key}: fields must be {sorted(expected)}")
        return
    base = set(CATALOG_FIELD_ROLES)
    allowed_sets = [base] + [
        (base - {replaced}) | {UNRESOLVED_FIELD} for replaced in REPLACEABLE_CATALOG_FIELDS
    ]
    if names not in allowed_sets:
        raise _invalid(
            f"{group.group_key}: fields must be id/text/uri, with at most id or uri "
            "replaced by unresolved"
        )


def _parse_group(raw: Any, position: int) -> ProfileGroup:
    where = f"groups[{position}]"
    _require_keys(raw, _GROUP_KEYS, _GROUP_KEYS, where)
    group_key = _str(raw["group_key"], f"{where}.group_key")
    if not _KEY_PATTERN.match(group_key):
        raise _invalid(f"{where}: group_key {group_key!r} is not a valid key")
    group_type = _str(raw["group_type"], f"{group_key}.group_type")
    if group_type not in GROUP_TYPES:
        raise _invalid(f"{group_key}: unknown group_type {group_type!r}")
    catalog_key = raw["catalog_key"]
    if catalog_key is not None and not isinstance(catalog_key, str):
        raise _invalid(f"{group_key}: catalog_key must be a string or null")
    jurisdiction = raw["jurisdiction"]
    if jurisdiction is not None:
        _str(jurisdiction, f"{group_key}.jurisdiction")
    duplicate_ordinal = raw["duplicate_ordinal"]
    if duplicate_ordinal is not None:
        _int(duplicate_ordinal, f"{group_key}.duplicate_ordinal")
    raw_fields = raw["fields"]
    if not isinstance(raw_fields, Mapping) or not raw_fields:
        raise _invalid(f"{group_key}.fields must be a non-empty object")
    fields = tuple(
        _parse_field(group_key, group_type, name, value) for name, value in raw_fields.items()
    )
    indexes = sorted(f.column_index for f in fields)
    if indexes != list(range(indexes[0], indexes[0] + len(indexes))):
        raise _invalid(f"{group_key}: field columns must be contiguous")
    first_column = _str(raw["first_column"], f"{group_key}.first_column")
    last_column = _str(raw["last_column"], f"{group_key}.last_column")
    if first_column != get_column_letter(indexes[0]) or last_column != get_column_letter(
        indexes[-1]
    ):
        raise _invalid(f"{group_key}: first_column/last_column do not match its fields")
    group = ProfileGroup(
        group_key=group_key,
        display_name=_str(raw["display_name"], f"{group_key}.display_name"),
        group_type=group_type,
        catalog_key=catalog_key,
        ordinal=_int(raw["ordinal"], f"{group_key}.ordinal"),
        jurisdiction=jurisdiction,
        duplicate_ordinal=duplicate_ordinal,
        first_column=first_column,
        last_column=last_column,
        fields=fields,
    )
    _check_field_set(group)
    return group


def _check_catalog_keys(groups: tuple[ProfileGroup, ...], rule: str) -> None:
    bound: list[ProfileGroup] = []
    for group in groups:
        if group.group_type in CORE_FIELD_ROLES:
            if group.catalog_key is not None:
                raise _invalid(f"{group.group_key}: core groups must have catalog_key null")
            continue
        if group.catalog_key is None or not _KEY_PATTERN.match(group.catalog_key):
            raise _invalid(f"{group.group_key}: catalog-bound groups need a valid catalog_key")
        bound.append(group)

    # Invariant 18: within one profile version a catalog_key maps to at most one group.
    by_key: dict[str, list[str]] = {}
    for group in bound:
        by_key.setdefault(group.catalog_key, []).append(group.group_key)  # type: ignore[arg-type]
    duplicates = {key: owners for key, owners in by_key.items() if len(owners) > 1}
    if duplicates:
        key, owners = next(iter(sorted(duplicates.items())))
        raise CreTemplateContractError(
            CRE_PROFILE_DUPLICATE_CATALOG_KEY,
            f"catalog_key {key!r} is bound to multiple groups {owners}",
            {"duplicates": duplicates},
        )

    if rule == "IDENTITY":
        mismatched = [g.group_key for g in bound if g.catalog_key != g.group_key]
        if mismatched:
            raise _invalid(
                "catalog_key_rule IDENTITY requires catalog_key == group_key",
                groups=mismatched,
            )


def _parse_structure(raw: Any, sheet_name: str) -> StructureSpec:
    _require_keys(raw, _STRUCTURE_KEYS, _STRUCTURE_KEYS, "structure")
    sheet_order = _str_list(raw["sheet_order"], "structure.sheet_order")
    if sheet_name not in sheet_order or len(set(sheet_order)) != len(sheet_order):
        raise _invalid("structure.sheet_order must list distinct sheets including sheet_name")
    hidden_raw = raw["hidden_sheets"]
    if not isinstance(hidden_raw, list):
        raise _invalid("structure.hidden_sheets must be a list")
    hidden: list[HiddenSheetSpec] = []
    for i, item in enumerate(hidden_raw):
        where = f"structure.hidden_sheets[{i}]"
        _require_keys(item, _HIDDEN_SHEET_KEYS, _HIDDEN_SHEET_KEYS, where)
        name = _str(item["name"], f"{where}.name")
        if name == sheet_name or name not in sheet_order:
            raise _invalid(f"{where}: hidden sheet must be a listed sheet other than sheet_name")
        hidden.append(
            HiddenSheetSpec(
                name=name,
                rows=_int(item["rows"], f"{where}.rows"),
                columns=_int(item["columns"], f"{where}.columns"),
                semantics=_str(item["semantics"], f"{where}.semantics"),
            )
        )
    return StructureSpec(
        sheet_order=sheet_order,
        freeze_panes=_str(raw["freeze_panes"], "structure.freeze_panes"),
        duplicate_highlight_fields=_str_list(
            raw["duplicate_highlight_fields"], "structure.duplicate_highlight_fields"
        ),
        text_format_fields=_str_list(raw["text_format_fields"], "structure.text_format_fields"),
        hidden_sheets=tuple(hidden),
    )


def validate_export_profile(data: Any) -> ExportProfile:
    """Validate raw profile data and return the immutable ExportProfile.

    Pure: no filesystem or workbook access, so synthetic profiles can be checked.
    """
    _require_keys(data, _PROFILE_KEYS, _PROFILE_KEYS, "profile")
    profile_id = _str(data["profile_id"], "profile_id")
    if not _KEY_PATTERN.match(profile_id):
        raise _invalid(f"profile_id {profile_id!r} is not a valid key")
    profile_version = _int(data["profile_version"], "profile_version")
    template_filename = _str(data["template_filename"], "template_filename")
    if (
        Path(template_filename).name != template_filename
        or "\\" in template_filename
        or not template_filename.endswith(".xlsx")
    ):
        raise _invalid("template_filename must be a plain .xlsx file name")
    template_sha256 = _str(data["template_sha256"], "template_sha256")
    if not _SHA256_PATTERN.match(template_sha256):
        raise _invalid("template_sha256 must be 64 lowercase hex characters")
    sheet_name = _str(data["sheet_name"], "sheet_name")
    header_row = _int(data["header_row"], "header_row")
    first_data_row = _int(data["first_data_row"], "first_data_row")
    if first_data_row <= header_row:
        raise _invalid("first_data_row must follow header_row")
    column_count = _int(data["column_count"], "column_count")
    catalog_key_rule = _str(data["catalog_key_rule"], "catalog_key_rule")
    if catalog_key_rule not in CATALOG_KEY_RULES:
        raise _invalid(f"catalog_key_rule must be one of {sorted(CATALOG_KEY_RULES)}")
    structure = _parse_structure(data["structure"], sheet_name)

    raw_groups = data["groups"]
    if not isinstance(raw_groups, list) or not raw_groups:
        raise _invalid("groups must be a non-empty list")
    groups = tuple(_parse_group(raw, i) for i, raw in enumerate(raw_groups))

    group_keys = [g.group_key for g in groups]
    if len(set(group_keys)) != len(group_keys):
        dupes = sorted(k for k, n in Counter(group_keys).items() if n > 1)
        raise _invalid("group_key values must be unique", group_keys=dupes)
    for core_type in CORE_FIELD_ROLES:
        if sum(1 for g in groups if g.group_type == core_type) > 1:
            raise _invalid(f"at most one {core_type} group is allowed")

    ordinals = [g.ordinal for g in groups]
    if ordinals != list(range(1, len(groups) + 1)):
        raise _invalid("group ordinals must be 1..N in list order")
    starts = [min(f.column_index for f in g.fields) for g in groups]
    if starts != sorted(starts):
        raise _invalid("groups must be listed in workbook column order")

    mappings = [f for g in groups for f in g.fields]
    indexes = [f.column_index for f in mappings]
    if len(set(indexes)) != len(indexes):
        dup_columns = sorted(i for i, n in Counter(indexes).items() if n > 1)
        raise _invalid("a column is mapped more than once", column_indexes=dup_columns)
    if sorted(indexes) != list(range(1, column_count + 1)):
        raise _invalid("field mappings must cover columns 1..column_count exactly once")
    keys = [f.key for f in mappings]
    if len(set(keys)) != len(keys):
        raise _invalid("normalized field keys must be unique")

    _check_catalog_keys(groups, catalog_key_rule)

    profile = ExportProfile(
        profile_id=profile_id,
        profile_version=profile_version,
        template_filename=template_filename,
        template_sha256=template_sha256,
        sheet_name=sheet_name,
        header_row=header_row,
        first_data_row=first_data_row,
        column_count=column_count,
        catalog_key_rule=catalog_key_rule,
        structure=structure,
        groups=groups,
    )
    for ref in structure.duplicate_highlight_fields + structure.text_format_fields:
        profile.resolve_field(ref)
    return profile


class ProfileRegistry:
    """Validated profiles keyed by (profile_id, profile_version).

    catalog_key uniqueness is enforced per version; the same catalog_key may
    map to different groups in different versions.
    """

    def __init__(self) -> None:
        self._profiles: dict[tuple[str, int], ExportProfile] = {}

    def register(self, data: Any) -> ExportProfile:
        profile = validate_export_profile(data)
        pair = (profile.profile_id, profile.profile_version)
        if pair in self._profiles:
            raise _invalid(f"profile {pair} is already registered")
        self._profiles[pair] = profile
        return profile

    def get(self, profile_id: str, profile_version: int) -> ExportProfile:
        profile = self._profiles.get((profile_id, profile_version))
        if profile is None or isinstance(profile_version, bool):
            raise CreTemplateContractError(
                CRE_PROFILE_UNKNOWN,
                f"no Export Profile {profile_id!r} version {profile_version!r}",
            )
        return profile

    def catalog_keys(self) -> frozenset[str]:
        """Every catalog_key declared by any registered profile version."""
        return frozenset(
            g.catalog_key
            for p in self._profiles.values()
            for g in p.groups
            if g.catalog_key is not None
        )

    def __iter__(self) -> Iterator[ExportProfile]:
        return iter(
            sorted(self._profiles.values(), key=lambda p: (p.profile_id, p.profile_version))
        )

    def __len__(self) -> int:
        return len(self._profiles)


def read_profile_file(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise _invalid(f"cannot read Export Profile {path.name}: {exc}") from exc


@lru_cache(maxsize=1)
def bundled_profile_registry() -> ProfileRegistry:
    registry = ProfileRegistry()
    for path in sorted(PROFILES_DIR.glob("*.json")):
        registry.register(read_profile_file(path))
    return registry


def load_export_profile(profile_id: str, profile_version: int) -> ExportProfile:
    """Return a bundled, validated Export Profile. Both arguments are required."""
    return bundled_profile_registry().get(profile_id, profile_version)


def clear_profile_cache() -> None:
    bundled_profile_registry.cache_clear()
