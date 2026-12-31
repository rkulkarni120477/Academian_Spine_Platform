"""Regenerate the parity goldens from the reference code (read-only oracle).

Usage (from ``backend/``)::

    set PYTHONDONTWRITEBYTECODE=1
    .\\.venv\\Scripts\\python.exe tests\\parity\\generate_goldens.py ^
        --reference-backend "..\\Reference Code\\stride-cre-spine-builder\\backend" --write

Without ``--write`` the script only checks that the reference imports and prints what it would write.
The reference tree is never written: bytecode writing is disabled and nothing is saved under it.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
GOLDEN = HERE / "golden"
REFERENCE_LABEL = "Reference Code/stride-cre-spine-builder/backend"


def _load_capture(reference_backend: Path):
    sys.path.insert(0, str(reference_backend))
    import app  # noqa: PLC0415 - must resolve from the reference tree

    resolved = Path(app.__file__).resolve()
    if not resolved.is_relative_to(reference_backend):
        raise SystemExit(f"'app' resolved to {resolved}, not the reference tree; refusing to continue")
    spec = importlib.util.spec_from_file_location("parity_capture", HERE / "capture.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _dump(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reference-backend", required=True, type=Path)
    parser.add_argument("--write", action="store_true", help="write golden files")
    args = parser.parse_args()

    reference = args.reference_backend.resolve()
    if not (reference / "app" / "main.py").is_file():
        raise SystemExit(f"not a backend tree: {reference}")

    capture = _load_capture(reference)
    data = capture.capture_all()
    national = data["national"]
    cre = data["cre"]
    contract = data["route_contract"]

    outputs = {
        GOLDEN / "national_14col.csv": ("bytes", national["csv_bytes"]),
        GOLDEN / "national_14col_xlsx_cells.json": ("json", {"sheets": national["xlsx_cells"], "states": national["xlsx_sheet_states"]}),
        GOLDEN / "cre_233col.json": (
            "json",
            {
                "profile_id": cre["profile_id"],
                "profile_version": cre["profile_version"],
                "content_sha256": cre["content_sha256"],
                "sheet_states": cre["sheet_states"],
                "sheets": cre["cells"],
            },
        ),
        GOLDEN / "route_contract.json": ("json", {"source": REFERENCE_LABEL, **contract}),
    }

    for path, (kind, payload) in outputs.items():
        print(f"{'write' if args.write else 'would write'}: {path.relative_to(HERE)}")
        if args.write:
            GOLDEN.mkdir(parents=True, exist_ok=True)
            if kind == "bytes":
                path.write_bytes(payload)
            else:
                _dump(path, payload)
    print(f"routes: {len(contract['routes'])}, capabilities: {len(contract['roles']['capability_roles'])}")


if __name__ == "__main__":
    main()
