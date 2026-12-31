# Phase A: baseline and parity harness

Status: implementation complete; final validation result below. Phase B has not started.

## Changed files

All additions are under `spine-platform/`:

- `.gitattributes`, `.gitignore`, `pytest.ini`, `README.md`.
- `parity/oracle.py`, `parity/runner.py`, `parity/refresh_goldens.py`:
  isolated offline reference capture, explicit golden refresh and source provenance.
- `parity/fixtures.json`, `parity/reference_auth_exceptions.json`:
  fixed synthetic national/CRE fixtures and explicit reference authentication gaps.
- `parity/conftest.py`, `parity/test_baseline.py`, `parity/test_guards.py`,
  `parity/requirements.txt`: tests and baseline dependency versions.
- `parity/golden/national_empty.csv`, `national_empty.xlsx`, `national_empty.json`,
  `national_populated.csv`, `national_populated.xlsx`, `national_populated.json`,
  `cre.xlsx`, `cre.json`, `contract.json`, `manifest.json`.
- `docs/DECISIONS-LOG.md`, `docs/PHASE-A-REPORT.md`.

The baseline records 138 HTTP routes, 30 capabilities, all four system roles,
OpenAPI schemas, custom-role filtering and fail-closed capability checks. The
manifest fingerprints 220 reference source/profile/template files. CSV is
compared byte-for-byte; workbooks are compared through stable cell/structure
snapshots, including a full-cell digest of formatted trailing template rows.

## Validation

Final pytest result: **21 passed in 105.07 seconds**, with no skips or failures.

```powershell
.\backend\.venv\Scripts\python.exe -B -m pytest -c spine-platform/pytest.ini spine-platform/parity -q
.\backend\.venv\Scripts\python.exe -m ruff check spine-platform/parity
.\backend\.venv\Scripts\python.exe -m ruff format --check spine-platform/parity
```

Ruff lint and format checks passed. Tests use the existing local Python 3.11
environment; a clean dependency install and application builds are outside Phase A.
An intermediate rerun exceeded the original 120-second oracle timeout. The adapter
now collects unused workbook object graphs before reloading the large CRE workbook
and allows 240 seconds for the isolated reference capture.
The full repository/image/config secret scan remains a Phase I gate. No claim is
made that the existing repository is secret-free.

## Deviations and limitations

- PostgreSQL replaces the prompt's SQS design, as explicitly confirmed by the user.
- Crawler execution moves into the shared backend image's worker service, replacing
  the crawler Lambda requirement. No crawler or infrastructure was changed in A.
- This validates reference baseline repeatability. The target export/API adapters,
  database-backed export eligibility/resolution, tenant isolation, business RBAC,
  MCP tools and agent approvals still require their later-phase tests.
- Reference `/`, `/health`, `/ready`, login and logout have no standard
  `get_current_user` dependency. They are inventoried, not approved as target
  authorization exceptions. Five such routes are expected in the baseline.
- The CRE template's 5,287 formatted rows are preserved; the fixture supplies three
  populated data rows. XLSX packaging timestamps are intentionally excluded.

The reference tree, existing root applications, existing untracked files,
architecture document and ADRs were not modified in this phase. No commit, push,
deployment or AWS resource creation was performed.

## Next gate

Await user go-ahead for Phase B. Remaining implementation questions and the
INV-1 through INV-9 evidence ledger are in [DECISIONS-LOG.md](DECISIONS-LOG.md).

## Proposed source-document changes (not applied)

1. Architecture: record Cognito, the AWS hosting topology and single-AZ envelope.
2. Architecture/ADR-005: record self-hosted LangSmith and pilot LangGraph scope.
3. Architecture: document integrated worker crawling and generation Lambda retirement.
4. Transformation prompt: replace SQS/retry/DLQ resources with PostgreSQL queue behavior.
5. PRD section 10: record the approved pilot LangGraph exception.
