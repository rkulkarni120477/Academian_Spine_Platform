"""Operator-only mapping of existing application identities to verified Cognito subjects.

No email auto-linking, account creation, password import or runtime admin endpoint.
The operator obtains subjects from the configured pool after verified onboarding.
"""

import json
import uuid
from dataclasses import dataclass

import sqlalchemy as sa


@dataclass(frozen=True)
class IdentityMapping:
    user_id: uuid.UUID
    subject: str
    memberships: tuple[tuple[uuid.UUID, str], ...]


def read_manifest(path):
    """Strict no-credential roster format; reject extra fields rather than ignoring them."""
    entries = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(entries, list) or not 1 <= len(entries) <= 10000:
        raise ValueError("A bounded identity mapping list is required")
    result, users, subjects = [], set(), set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"user_id", "cognito_sub", "memberships"}:
            raise ValueError(
                "Manifest accepts only application ID, verified subject and memberships"
            )
        user_id, subject = uuid.UUID(entry["user_id"]), entry["cognito_sub"]
        if (
            not isinstance(subject, str)
            or not 1 <= len(subject) <= 256
            or user_id in users
            or subject in subjects
        ):
            raise ValueError("Invalid or duplicate identity mapping")
        memberships = entry["memberships"]
        if not isinstance(memberships, list) or not memberships:
            raise ValueError("Expected memberships are required")
        parsed = []
        for membership in memberships:
            if not isinstance(membership, dict):
                raise ValueError("Invalid expected membership")
            if set(membership) != {"tenant_id", "role"} or membership["role"] not in {
                "CREATOR",
                "SME_REVIEWER",
                "ADMIN",
                "VIEWER",
            }:
                raise ValueError("Invalid expected membership")
            parsed.append((uuid.UUID(membership["tenant_id"]), membership["role"]))
        if len({tenant for tenant, _ in parsed}) != len(parsed):
            raise ValueError("Duplicate tenant membership")
        result.append(IdentityMapping(user_id, subject, tuple(parsed)))
        users.add(user_id)
        subjects.add(subject)
    return tuple(result)


def reconcile_existing_identities(engine, mappings, *, apply=False):
    """Validate an authorized manifest against existing records, optionally bind subjects.

    Requires the separate migration login. All rows are checked before any write;
    existing different subject links, inactive identities and role drift abort.
    Preserves IDs, email, memberships, custom roles, content and password fields.
    """
    with engine.begin() as connection:
        if not connection.scalar(
            sa.text("SELECT pg_has_role(current_user,'spine_migrator','MEMBER')")
        ):
            raise PermissionError("Separate migration role required for identity onboarding")
        connection.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
        for mapping in mappings:
            user = (
                connection.execute(
                    sa.text(
                        "SELECT cognito_sub,is_active FROM public.users WHERE id=:id FOR UPDATE"
                    ),
                    {"id": mapping.user_id},
                )
                .mappings()
                .one_or_none()
            )
            if (
                not user
                or not user["is_active"]
                or user["cognito_sub"] not in (None, mapping.subject)
            ):
                raise ValueError("Missing, inactive or already-linked application identity")
            for tenant, role in mapping.memberships:
                connection.execute(
                    sa.text("SELECT set_config('app.tenant_id',:id,true)"), {"id": str(tenant)}
                )
                found = connection.scalar(
                    sa.text("""
                    SELECT m.role FROM public.tenant_memberships m
                    JOIN public.tenants t ON t.id=m.tenant_id
                    WHERE m.tenant_id=:tenant AND m.user_id=:user
                      AND m.is_active AND t.is_active FOR SHARE OF m,t
                """),
                    {"tenant": tenant, "user": mapping.user_id},
                )
                if found != role:
                    raise ValueError("Missing/inactive membership or role drift")
            other = connection.scalar(
                sa.text("SELECT id FROM public.users WHERE cognito_sub=:sub AND id<>:id"),
                {"sub": mapping.subject, "id": mapping.user_id},
            )
            if other is not None:
                raise ValueError("Cognito subject is already linked to another user")
        if apply:
            for mapping in mappings:
                connection.execute(
                    sa.text("UPDATE public.users SET cognito_sub=:sub WHERE id=:id"),
                    {"sub": mapping.subject, "id": mapping.user_id},
                )
    return len(mappings)


def main():
    import argparse
    from pathlib import Path

    from spine_platform.db.session import migration_engine_from_environment

    parser = argparse.ArgumentParser(
        description="Validate operator-approved Cognito identity links"
    )
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--apply", action="store_true", help="Bind subjects after full validation")
    args = parser.parse_args()
    mappings = read_manifest(args.manifest)
    engine = migration_engine_from_environment()
    try:
        count = reconcile_existing_identities(engine, mappings, apply=args.apply)
        print(f"{'Applied' if args.apply else 'Validated'} {count} identity mappings")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
