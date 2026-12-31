"""Offline, read-only reference adapter. Run in a fresh interpreter, never the API."""

from __future__ import annotations

import argparse
import gc
import hashlib
import io
import json
import os
import platform
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "Reference Code" / "stride-cre-spine-builder" / "backend"
FIXTURES = Path(__file__).parent / "fixtures.json"


def install_guards():
    """Fail closed on network access, dotenv reads, and reference-tree writes."""
    sys.dont_write_bytecode = True
    mutating = {
        "os.remove",
        "os.rmdir",
        "os.mkdir",
        "os.rename",
        "os.chmod",
        "os.truncate",
    }

    def audit(event, args):
        if event in {
            "socket.connect",
            "socket.bind",
            "socket.getaddrinfo",
            "subprocess.Popen",
        }:
            raise RuntimeError(f"Offline oracle forbids {event}")
        if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(args[0])).resolve()
            if path.name == ".env" or path.name.startswith(".env."):
                raise RuntimeError("Oracle must not read dotenv files")
            flags = args[2] or 0
            if path.is_relative_to(REFERENCE.parent) and flags & (
                os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
            ):
                raise RuntimeError("Oracle must not write to the reference tree")
        if event in mutating:
            for value in args[:2]:
                if isinstance(value, (str, bytes, os.PathLike)):
                    if (
                        Path(os.fsdecode(value))
                        .resolve()
                        .is_relative_to(REFERENCE.parent)
                    ):
                        raise RuntimeError("Oracle must not mutate the reference tree")

    sys.addaudithook(audit)


def load_reference():
    sys.path.insert(0, str(REFERENCE))
    import app

    if not Path(app.__file__).resolve().is_relative_to(REFERENCE):
        raise RuntimeError(
            "Wrong app package: refusing to capture a target as the oracle"
        )
    from app.core import config

    # Override configuration only; all export, routing, and RBAC code is real.
    # No dotenv, inherited secrets, startup/lifespan, database, or model calls.
    settings = config.Settings(_env_file=None, app_env="test", mcp_mount_on_api=False)
    config.get_settings = lambda: settings
    return settings


def workbook_snapshot(content):
    import openpyxl

    # The reference builder creates cyclic workbook graphs. Release them before
    # loading its output to keep the large formatted CRE template within memory.
    gc.collect()
    workbook = openpyxl.load_workbook(io.BytesIO(content), data_only=False)

    def sheet_snapshot(sheet):
        rows, types, formats = [], [], []
        digest = hashlib.sha256()
        last_populated = 1
        dimensions = [sheet.max_row, sheet.max_column]
        for index, cells in enumerate(sheet.iter_rows(), start=1):
            values = [cell.value for cell in cells]
            cell_types = [cell.data_type for cell in cells]
            cell_formats = [cell.number_format for cell in cells]
            digest.update(
                json.dumps(
                    [values, cell_types, cell_formats],
                    ensure_ascii=False,
                    separators=(",", ":"),
                ).encode("utf-8")
                + b"\n"
            )
            rows.append(values)
            types.append(cell_types)
            formats.append(cell_formats)
            if any(value is not None for value in values):
                last_populated = index
        return {
            "dimensions": dimensions,
            "all_cells_sha256": digest.hexdigest(),
            "state": sheet.sheet_state,
            "freeze_panes": str(sheet.freeze_panes) if sheet.freeze_panes else None,
            "merged_ranges": sorted(str(r) for r in sheet.merged_cells.ranges),
            # Template has 5,287 formatted rows, mostly empty. Preserve their
            # dimensions and full cell digest without megabytes of repeated nulls.
            "rows": rows[:last_populated],
            "types": types[:last_populated],
            "formats": formats[:last_populated],
            "conditional_formats": [
                {"ranges": str(cf.sqref), "types": [rule.type for rule in cf.rules]}
                for cf in sheet.conditional_formatting
            ],
        }

    try:
        return {
            "sheet_order": workbook.sheetnames,
            "sheets": {
                sheet.title: sheet_snapshot(sheet) for sheet in workbook.worksheets
            },
        }
    finally:
        workbook.close()


def dependency_names(dependant):
    names = set()
    for child in dependant.dependencies:
        call = child.call
        names.add(f"{call.__module__}.{call.__qualname__}")
        names.update(dependency_names(child))
    return sorted(names)


def capture_contract():
    from fastapi.routing import APIRoute

    from app.admin.catalogue import PERMISSION_CATALOGUE, ROLE_CATALOGUE
    from app.auth.capabilities import (
        CustomRoleGrant,
        effective_custom_role_capabilities,
        has_capability,
    )
    from app.db.enums import UserRole
    from app.main import app

    codes = sorted(str(row["code"]) for row in PERMISSION_CATALOGUE)
    matrix = {}
    custom = {}
    for role in UserRole:
        for active in (True, False):
            actor = SimpleNamespace(role=role, is_active=active)
            matrix[f"{role.value}:{'active' if active else 'inactive'}"] = {
                code: has_capability(actor, code)
                for code in [*codes, "unknown.capability"]
            }
            grant = CustomRoleGrant(
                role, frozenset([*codes, "unknown.capability"]), active
            )
            custom[f"{role.value}:{active}"] = sorted(
                effective_custom_role_capabilities(grant)
            )
    matrix["anonymous"] = {code: has_capability(None, code) for code in codes}
    matrix["unknown_role"] = {
        code: has_capability(SimpleNamespace(role="UNKNOWN", is_active=True), code)
        for code in codes
    }
    routes = [
        {
            "path": route.path,
            "methods": sorted(route.methods),
            "status_code": route.status_code,
            "dependencies": dependency_names(route.dependant),
        }
        for route in app.routes
        if isinstance(route, APIRoute)
    ]
    return {
        "routes": sorted(routes, key=lambda r: (r["path"], r["methods"])),
        "roles": sorted(role.value for role in UserRole),
        "role_catalogue": ROLE_CATALOGUE,
        "permission_catalogue": PERMISSION_CATALOGUE,
        "capability_matrix": matrix,
        "custom_role_matrix": custom,
        "openapi": app.openapi(),
        "scope": "HTTP API with MCP mounting disabled; MCP tool parity belongs to Phase G",
    }


def capture(output):
    import uuid

    from app.export.csv_builder import build_csv_bytes
    from app.export.xlsx_builder import build_xlsx_bytes
    from app.export.cre.builder import build_workbook
    from app.export.cre.constants import (
        CRE_DEFAULT_PROFILE_ID,
        CRE_DEFAULT_PROFILE_VERSION,
    )
    from app.export.cre.profile import load_export_profile
    from app.export.cre.readiness import ResolvedRow

    fixture = json.loads(FIXTURES.read_text(encoding="utf-8"))
    artifacts = {}
    for case, values in fixture["national"].items():
        artifacts[f"national_{case}.csv"] = build_csv_bytes(values["rows"])
        content = build_xlsx_bytes(values["rows"], self_check=values["self_check"])
        artifacts[f"national_{case}.xlsx"] = content
        artifacts[f"national_{case}.json"] = workbook_snapshot(content)
    profile = load_export_profile(CRE_DEFAULT_PROFILE_ID, CRE_DEFAULT_PROFILE_VERSION)
    # Values are fixture-supplied; unresolved fields deliberately stay blank.
    rows = [
        ResolvedRow(concept_id=uuid.UUID(row["concept_id"]), values=row["values"])
        for row in fixture["cre_rows"]
    ]
    built = build_workbook(profile, rows)
    artifacts["cre.xlsx"] = built.content
    artifacts["cre.json"] = {
        "profile_id": profile.profile_id,
        "profile_version": profile.profile_version,
        "template_sha256": profile.template_sha256,
        "content_sha256": built.content_sha256,
        "column_count": profile.column_count,
        "header_row": profile.header_row,
        "first_data_row": profile.first_data_row,
        "unresolved_columns": [
            m.column_index
            for m in profile.physical_columns()
            if m.field_role == "UNRESOLVED"
        ],
        **workbook_snapshot(built.content),
    }
    artifacts["contract.json"] = capture_contract()
    output.mkdir(parents=True, exist_ok=True)
    for name, value in artifacts.items():
        path = output / name
        if isinstance(value, bytes):
            path.write_bytes(value)
        else:
            path.write_text(
                json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
    return artifacts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    target = ROOT / "spine-platform"
    if not output.is_relative_to(target):
        parser.error("output must be inside spine-platform")
    # Python's Windows platform probe may invoke `ver`; finish it before locking
    # down subprocesses, and before importing any reference application code.
    platform.uname()
    install_guards()
    load_reference()
    artifacts = capture(output)
    print(f"Captured {len(artifacts)} reference artifacts (offline, read-only).")


if __name__ == "__main__":
    main()
