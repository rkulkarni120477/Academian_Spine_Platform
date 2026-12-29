# Backend

FastAPI API with SQLAlchemy 2.x and Alembic on PostgreSQL. Phase 3 covers configuration, the database, the first migration, authentication, tenant isolation, and tests. Phase 4 adds Spine features, sources and crawling, generation (LangGraph on Bedrock, with Ollama only for the admin input generator), USMO and catalog authority, MCP with human-approved writes, and K-12 generation. Migrations run `0001` through `0011`; `alembic heads` should show a single head.

## Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env   # then fill in locally; never commit .env
```

Python 3.11 or later. The reference app pins 3.12; this backend runs on 3.11 locally.

## Run

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- `GET /health`: liveness (public)
- `GET /ready`: readiness, checks the database (public)
- `POST /api/v1/auth/login`: requires `X-Tenant-Slug`; rate-limited
- `GET /api/v1/auth/me`: requires a bearer token and `X-Tenant-Slug`
- `POST /api/v1/auth/logout`: revokes the current session

Local docs are at `/docs` in `local` and `test` only.

## Migrations

Run as the schema owner. The owner connection string is passed for one command, not written to a file:

```powershell
$env:MIGRATION_DATABASE_URL = 'postgresql+psycopg://<owner>:<password>@localhost:5432/academian_platform_dev'
.\.venv\Scripts\python.exe -m alembic upgrade head
Remove-Item Env:MIGRATION_DATABASE_URL
```

## Tests

Unit tests run without a database. Integration tests need both connection strings, set in the environment:

```powershell
$env:ACADEMIAN_TEST_DATABASE_URL = 'postgresql+psycopg://spine_app:<password>@localhost:5432/academian_platform_test'
$env:ACADEMIAN_TEST_OWNER_URL    = 'postgresql+psycopg://<owner>:<password>@localhost:5432/academian_platform_test'
.\.venv\Scripts\python.exe -m pytest
```

Without them, the integration tests are skipped.

## Quality checks

```powershell
.\.venv\Scripts\python.exe -m ruff check app tests alembic
.\.venv\Scripts\python.exe -m ruff format --check app tests alembic
.\.venv\Scripts\python.exe -m mypy app
```

## Design notes

- **Tenant isolation:** shared schema with `tenant_id`, enforced by PostgreSQL row-level security on `tenant_memberships` and `auth_sessions`. The runtime role `spine_app` is not a superuser and has no `BYPASSRLS`. Tenant context is set per transaction with `set_config(..., true)`.
- **Tenant selection:** each API request names its tenant in `X-Tenant-Slug`. A token is valid only for the tenant it was issued for.
- **Passwords:** bcrypt, the same scheme as the reference app, so existing hashes from the real roster can be carried over unchanged.
- **Tokens:** HS256 JWT tied to a server-side session row. Logout and deactivation take effect immediately.
- **Login errors:** unknown email, wrong password, and missing membership return the same response, and timing is equalized.
- **Rate limiting:** in-process, per tenant and email plus per client address. Counters reset on restart and are not shared across instances (ADR-007 single-instance envelope).

## Open items

- The real user roster. Only the demo accounts from `Database/seed/` exist.
- The test owner role. Migrations and database-backed tests have not been run against PostgreSQL.
- Operator-provided USMO, catalog and K-12 taxonomy data. The CRE export returns 409 until it is loaded.
- Live Bedrock calls are opt-in (`ACADEMIAN_LIVE_BEDROCK=1`) and have not been run.
- The P8 crosswalk stays disabled until its data and criteria are approved.
