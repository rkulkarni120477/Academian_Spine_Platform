"""Phase A verifies reference reproducibility, not an unbuilt target application."""

import csv
import hashlib
import io
import json
from pathlib import Path

import pytest

from runner import HERE

GOLDEN = HERE / "golden"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", ["empty", "populated"])
def test_national_csv_bytes_match_golden(reference_output, case):
    assert (reference_output / f"national_{case}.csv").read_bytes() == (
        GOLDEN / f"national_{case}.csv"
    ).read_bytes()


@pytest.mark.parametrize("case", ["empty", "populated"])
def test_national_xlsx_matches_golden(reference_output, case):
    assert read_json(reference_output / f"national_{case}.json") == read_json(
        GOLDEN / f"national_{case}.json"
    )


@pytest.mark.parametrize("case", ["empty", "populated"])
def test_inv2_national_is_14_columns(reference_output, case):
    csv_rows = list(
        csv.reader(
            io.StringIO(
                (reference_output / f"national_{case}.csv").read_bytes().decode("utf-8")
            )
        )
    )
    xlsx = read_json(reference_output / f"national_{case}.json")["sheets"]["Spine"]
    expected_count = (
        len(read_json(HERE / "fixtures.json")["national"][case]["rows"]) + 1
    )
    assert len(csv_rows) == len(xlsx["rows"]) == expected_count
    assert all(len(row) == 14 for row in csv_rows + xlsx["rows"])


def test_formula_safety_and_leading_zero_text(reference_output):
    national = read_json(reference_output / "national_populated.json")["sheets"][
        "Spine"
    ]
    values = [cell for row in national["rows"] for cell in row]
    for original in [
        "=SUM(1,2) risky formula",
        "+literal text",
        "-literal text",
        "@literal text",
    ]:
        assert "'" + original in values
        assert original not in values
    assert "00002" in values
    assert 'Say "hello"\nthen stop \u2014 caf\u00e9 \u0394' in values
    assert not any(value == "f" for row in national["types"] for value in row)


def test_cre_content_and_structure_match_golden(reference_output):
    assert read_json(reference_output / "cre.json") == read_json(GOLDEN / "cre.json")


def test_inv2_cre_profile_is_233_columns(reference_output):
    cre = read_json(reference_output / "cre.json")
    rows = cre["sheets"]["CRE Matrix"]["rows"]
    assert cre["column_count"] == 233
    assert len(rows) == len(read_json(HERE / "fixtures.json")["cre_rows"]) + 1
    assert all(len(row) == 233 for row in rows)
    assert cre["sheet_order"] == ["CRE Matrix", "Sheet1"]
    assert cre["sheets"]["Sheet1"]["state"] == "hidden"
    assert cre["sheets"]["CRE Matrix"]["freeze_panes"] == "A2"
    assert rows[2][4] == 'Say "hello", then\nexplain caf\u00e9 \u0394'
    for row in rows[cre["first_data_row"] - 1 :]:
        assert all(row[index - 1] is None for index in cre["unresolved_columns"])


@pytest.mark.parametrize(
    "field",
    [
        "routes",
        "openapi",
        "role_catalogue",
        "permission_catalogue",
        "capability_matrix",
        "custom_role_matrix",
    ],
)
def test_route_and_role_contract(reference_output, field):
    assert (
        read_json(reference_output / "contract.json")[field]
        == read_json(GOLDEN / "contract.json")[field]
    )


def test_inv9_roles_and_fail_closed_capabilities(reference_output):
    contract = read_json(reference_output / "contract.json")
    assert set(contract["roles"]) == {"CREATOR", "SME_REVIEWER", "ADMIN", "VIEWER"}
    for actor, permissions in contract["capability_matrix"].items():
        if actor.endswith(":inactive") or actor in {"anonymous", "unknown_role"}:
            assert not any(permissions.values())
        if "unknown.capability" in permissions:
            assert permissions["unknown.capability"] is False


def test_reference_authentication_gaps_are_explicit(reference_output):
    contract = read_json(reference_output / "contract.json")
    gaps = [
        {"path": route["path"], "methods": route["methods"]}
        for route in contract["routes"]
        if "app.auth.dependencies.get_current_user" not in route["dependencies"]
    ]
    assert gaps == read_json(HERE / "reference_auth_exceptions.json")
    # This is a baseline inventory, not proof of target INV-5 compliance.


def test_golden_artifact_integrity():
    manifest = read_json(GOLDEN / "manifest.json")
    for name, expected in manifest["artifacts"].items():
        assert hashlib.sha256((GOLDEN / name).read_bytes()).hexdigest() == expected, (
            name
        )
    assert (
        hashlib.sha256((HERE / "fixtures.json").read_bytes()).hexdigest()
        == manifest["fixtures_sha256"]
    )


def test_oracle_source_has_not_drifted():
    manifest = read_json(GOLDEN / "manifest.json")
    reference = HERE.parents[1] / Path(manifest["reference_source"])
    for name, expected in manifest["reference_files"].items():
        assert (
            hashlib.sha256((reference / name).read_bytes()).hexdigest() == expected
        ), name


def test_stored_workbooks_reproduce_snapshots():
    from oracle import workbook_snapshot

    for name in ["national_empty", "national_populated", "cre"]:
        snapshot = workbook_snapshot((GOLDEN / f"{name}.xlsx").read_bytes())
        expected = read_json(GOLDEN / f"{name}.json")
        assert snapshot == {key: expected[key] for key in snapshot}
