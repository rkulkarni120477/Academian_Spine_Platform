"""CRE workbook unit tests. No database: profile, template, resolver, builder, and route gating."""

from __future__ import annotations

import io
import uuid

import openpyxl
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.export_cre import router
from app.export.cre.builder import build_workbook
from app.export.cre.constants import CRE_TEMPLATE_SHA256_BY_FILENAME
from app.export.cre.profile import UNRESOLVED_ROLE, load_export_profile
from app.export.cre.resolve import (
    BLOCK_NO_VALUES,
    AuthorityEntry,
    ConceptInput,
    ReferenceData,
    resolve_rows,
)
from app.export.cre.template import load_template
from app.services.export.cre import CRE_PROFILE_ID, CRE_PROFILE_VERSION
from app.services.spine.contract import FIELD_TO_HEADER


def _profile():
    return load_export_profile(CRE_PROFILE_ID, CRE_PROFILE_VERSION)


def _national_row(course: str) -> dict[str, str]:
    return {name: "" for name in FIELD_TO_HEADER} | {"course_id_national": course}


# SYNTHETIC FIXTURE: not authoritative data. Operators supply the real USMO, taxonomy and catalog files.
def _reference() -> ReferenceData:
    return ReferenceData(
        subject_names={"FIXTURE_SUBJECT": "Fixture Subject"},
        active_catalog_keys=frozenset({"ADVANCE_CTE"}),
    )


def _concept(
    status: str = "APPROVED", subject: str | None = "FIXTURE_SUBJECT", **kwargs
) -> ConceptInput:
    usmo = AuthorityEntry(
        usmo_id="FIXTURE-USMO-1", title="Fixture USMO text", k12_subject_code=subject
    )
    return ConceptInput(
        concept_id=kwargs.pop("concept_id", uuid.uuid4()),
        status=status,
        spine_row=_national_row("A") | {"national_cluster": "Fixture cluster"},
        usmo=usmo,
        alignments=tuple(kwargs.pop("alignments", ())),
    )


def test_profile_has_233_columns_and_pinned_template() -> None:
    profile = _profile()
    columns = profile.physical_columns()
    assert profile.column_count == 233
    assert [m.column_index for m in columns] == list(range(1, 234))
    assert profile.template_sha256 == CRE_TEMPLATE_SHA256_BY_FILENAME[profile.template_filename]
    assert len(profile.groups) == 78


def test_bundled_template_passes_sha_and_structure_checks() -> None:
    workbook = load_template(_profile())
    assert workbook.sheetnames[0] == _profile().sheet_name
    workbook.close()


def test_headers_follow_profile_order() -> None:
    profile = _profile()
    sheet = load_template(profile)[profile.sheet_name]
    headers = [
        sheet.cell(profile.header_row, m.column_index).value for m in profile.physical_columns()
    ]
    assert headers == [m.header for m in profile.physical_columns()]


def test_resolver_without_approved_concepts_blocks_with_no_values() -> None:
    resolution = resolve_rows(_profile(), [], _reference())
    assert [b["code"] for b in resolution.blocking] == [BLOCK_NO_VALUES]
    assert resolution.rows == []


def test_resolver_rejects_misaligned_inputs() -> None:
    with pytest.raises(TypeError):
        resolve_rows(_profile(), [_concept()], None)  # type: ignore[arg-type]


def test_builder_writes_233_columns_and_neutralises_formula_cells() -> None:
    profile = _profile()
    resolution = resolve_rows(profile, [_concept()], _reference())
    writable = [m for m in profile.physical_columns() if m.field_role != UNRESOLVED_ROLE]
    target = writable[0]
    resolution.rows[0].values[f"{target.group_key}.{target.name}"] = '=HYPERLINK("x")'
    built = build_workbook(profile, resolution.rows)

    assert len(built.content_sha256) == 64 and len(built.output_sha256) == 64
    saved = openpyxl.load_workbook(io.BytesIO(built.content))
    try:
        assert saved.sheetnames == list(profile.structure.sheet_order)
        sheet = saved[profile.sheet_name]
        assert sheet.max_column == 233
        assert sheet.cell(profile.first_data_row, target.column_index).value == '\'=HYPERLINK("x")'
        assert sheet.cell(profile.first_data_row + 1, target.column_index).value is None
    finally:
        saved.close()


def test_builder_output_is_deterministic_by_content() -> None:
    profile = _profile()
    target = next(m for m in profile.physical_columns() if m.field_role != UNRESOLVED_ROLE)

    def build_once():
        resolution = resolve_rows(profile, [_concept()], _reference())
        resolution.rows[0].values[f"{target.group_key}.{target.name}"] = "Value"
        return build_workbook(profile, resolution.rows)

    assert build_once().content_sha256 == build_once().content_sha256


def test_route_denies_unauthenticated_requests() -> None:
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    response = client.get(f"/api/v1/spines/{uuid.uuid4()}/versions/{uuid.uuid4()}/cre-export")
    assert response.status_code == 401


def test_route_is_guarded_by_authenticated_principal() -> None:
    from app.api.deps import authenticated_principal

    route = next(r for r in router.routes if getattr(r, "path", "").endswith("/cre-export"))
    called = {c.call for c in route.dependant.dependencies}
    assert authenticated_principal in called
