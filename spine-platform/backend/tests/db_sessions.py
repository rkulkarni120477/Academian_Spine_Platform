"""Test helper: issue a database bearer token (the runtime identity) for a seeded member.

Uses the owner engine, so it can sync tenant_user_roles from memberships the way migration 0038 does,
then calls the same SECURITY DEFINER function the login route uses.
"""

import uuid

import sqlalchemy as sa

from spine_platform.auth.database import TOKEN_TTL_SECONDS, new_token, token_hash


def session_token(owner_engine, user: uuid.UUID, tenant: uuid.UUID | None = None) -> str:
    token = new_token()
    with owner_engine.begin() as c:
        c.execute(sa.text("SELECT set_config('app.identity_function', 'on', true)"))
        c.execute(
            sa.text(
                "INSERT INTO tenant_user_roles (tenant_id, user_id, role) "
                "SELECT tenant_id, user_id, role FROM tenant_memberships "
                "WHERE user_id = :u ON CONFLICT DO NOTHING"
            ),
            {"u": user},
        )
        c.execute(
            sa.text("SELECT identity_session_create(:u, :h, :ttl, :scope)"),
            {"u": user, "h": token_hash(token), "ttl": TOKEN_TTL_SECONDS, "scope": tenant},
        )
    return token
