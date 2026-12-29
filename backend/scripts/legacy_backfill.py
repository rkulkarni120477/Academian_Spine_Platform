"""Operator script: run legacy backfill (P9) for one tenant.

Usage (from backend/, with the runtime DATABASE_URL in the environment):
  python scripts/legacy_backfill.py --tenant-slug <slug> --operator-email <email> \
      --catalog-version-id <uuid> [--catalog-version-id <uuid> ...]

The operator must be an ADMIN member of the tenant. Writes PROPOSED concepts and
alignments only. Prints counts, never connection strings or secrets.
"""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.api.deps import parse_tenant_slug, resolve_tenant_id  # noqa: E402
from app.db.models import MembershipRole, TenantMembership, User  # noqa: E402
from app.db.session import get_session_factory, set_tenant_context  # noqa: E402
from app.services.backfill.legacy import BackfillError, run_backfill  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Legacy backfill for one tenant (P9).")
    parser.add_argument("--tenant-slug", required=True)
    parser.add_argument("--operator-email", required=True)
    parser.add_argument("--catalog-version-id", action="append", required=True, type=uuid.UUID)
    args = parser.parse_args(argv)

    slug = parse_tenant_slug(args.tenant_slug)
    session = get_session_factory()()
    try:
        tenant_id = resolve_tenant_id(session, slug)
        set_tenant_context(session, tenant_id)
        operator = session.scalar(
            select(User.id)
            .join(TenantMembership, TenantMembership.user_id == User.id)
            .where(
                User.email == args.operator_email.strip().lower(),
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.role == MembershipRole.ADMIN,
            )
        )
        if operator is None:
            print("operator is not an ADMIN member of this tenant", file=sys.stderr)
            return 2
        result = run_backfill(session, tenant_id, args.catalog_version_id)
        session.commit()
    except BackfillError as exc:
        session.rollback()
        print(f"backfill refused: {exc}", file=sys.stderr)
        return 2
    except Exception:
        session.rollback()
        print("backfill failed; no changes were committed", file=sys.stderr)
        return 1
    finally:
        session.close()
    for name in (
        "versions_scanned",
        "rows_scanned",
        "rows_matched",
        "rows_unmatched",
        "concepts_created",
        "alignments_created",
        "skipped_existing",
    ):
        print(f"{name}={getattr(result, name)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
