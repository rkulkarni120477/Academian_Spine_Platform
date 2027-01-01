"""Tenant administration: list members, add members, change roles, enable or disable, reset passwords.

Every write calls a SECURITY DEFINER function that checks the caller's authority in the database
(identity_authority and identity_check_grant). These functions also refuse any change that would
leave a tenant without an active ADMIN. Each successful write leaves an audit event in the tenant.
"""

from __future__ import annotations

import json
import re
import uuid

import sqlalchemy as sa

from spine_platform.auth.database import ASSIGNABLE_ROLES, primary_role
from spine_platform.auth.local import hash_password
from spine_platform.db.session import TenantContext, TenantSession

EMAIL = re.compile(r"[^@\s]{1,64}@[^@\s]{1,253}")
MIN_PASSWORD = 10
MAX_PASSWORD = 256

_SQLSTATE = {
    "42501": (403, "FORBIDDEN"),
    "P0001": (409, "CONFLICT"),
    "P0002": (404, "NOT_FOUND"),
    "22023": (422, "INVALID_REQUEST"),
}


class AdminError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _validate_roles(roles) -> list[str]:
    if not isinstance(roles, list) or not roles or any(role not in ASSIGNABLE_ROLES for role in roles):
        raise AdminError(422, "INVALID_ROLE", "Roles must be ADMIN, CREATOR, SME_REVIEWER or VIEWER")
    return sorted(set(roles), key=ASSIGNABLE_ROLES.index)


def _validate_password(password) -> str:
    if not isinstance(password, str) or not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise AdminError(422, "INVALID_PASSWORD", f"Password must be {MIN_PASSWORD} to {MAX_PASSWORD} characters")
    return password


def _database_error(exc: sa.exc.DBAPIError) -> AdminError:
    state = getattr(exc.orig, "sqlstate", None)
    status, code = _SQLSTATE.get(state, (500, "INTERNAL_ERROR"))
    diag = getattr(exc.orig, "diag", None)
    message = getattr(diag, "message_primary", None) or "Request could not be completed"
    return AdminError(status, code, message)


def _audit(session, actor, action: str, entity: str, details: dict) -> None:
    session.execute(
        sa.text(
            "INSERT INTO audit_events (id, tenant_id, action, entity_type, entity_id, details) "
            "VALUES (:id, :tenant, :action, 'tenant_member', :entity, CAST(:details AS jsonb))"
        ),
        {
            "id": uuid.uuid4(),
            "tenant": actor.tenant_id,
            "action": action,
            "entity": entity,
            "details": json.dumps(details),
        },
    )


def _call(engine, actor, sql: str, params: dict, audit_action: str, entity: str, details: dict):
    try:
        with TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id)) as session:
            value = session.execute(sa.text(sql), params).scalar()
            _audit(session, actor, audit_action, entity, details)
            session.commit()
            return value
    except sa.exc.DBAPIError as exc:
        raise _database_error(exc) from exc


def list_members(engine, actor) -> list[dict]:
    with TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id)) as session:
        rows = (
            session.execute(
                sa.text(
                    """
                SELECT u.id, u.email::text AS email, u.name::text AS name, m.is_active,
                       m.role::text AS primary_role,
                       COALESCE(array_agg(r.role::text ORDER BY r.role)
                                FILTER (WHERE r.role IS NOT NULL), '{}') AS roles
                  FROM tenant_memberships m
                  JOIN users u ON u.id = m.user_id
                  LEFT JOIN tenant_user_roles r
                         ON r.tenant_id = m.tenant_id AND r.user_id = m.user_id
                 WHERE m.tenant_id = :tenant
                 GROUP BY u.id, u.email, u.name, m.is_active, m.role
                 ORDER BY u.email
                """
                ),
                {"tenant": actor.tenant_id},
            )
            .mappings()
            .all()
        )
    return [
        {
            "user_id": str(row["id"]),
            "email": row["email"],
            "name": row["name"],
            "is_active": row["is_active"],
            "primary_role": row["primary_role"],
            "roles": [role for role in ASSIGNABLE_ROLES if role in row["roles"]],
        }
        for row in rows
    ]


def create_member(engine, actor, *, email, name, password, roles) -> str:
    if not isinstance(email, str) or not EMAIL.fullmatch(email.strip()):
        raise AdminError(422, "INVALID_EMAIL", "Enter a valid email address")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 120:
        raise AdminError(422, "INVALID_NAME", "Name must be 1 to 120 characters")
    roles = _validate_roles(roles)
    email = email.strip().lower()
    password = _validate_password(password)
    user_id = _call(
        engine,
        actor,
        "SELECT admin_create_member(:actor, :tenant, :email, :name, :hash, :roles, :primary)",
        {
            "actor": actor.user_id,
            "tenant": actor.tenant_id,
            "email": email,
            "name": name.strip(),
            "hash": hash_password(password),
            "roles": roles,
            "primary": primary_role(roles),
        },
        "member.created",
        email,
        {"roles": roles},
    )
    return str(user_id)


def set_roles(engine, actor, user_id: uuid.UUID, roles) -> None:
    roles = _validate_roles(roles)
    _call(
        engine,
        actor,
        "SELECT admin_set_member_roles(:actor, :tenant, :user, :roles, :primary)",
        {
            "actor": actor.user_id,
            "tenant": actor.tenant_id,
            "user": user_id,
            "roles": roles,
            "primary": primary_role(roles),
        },
        "member.roles_changed",
        str(user_id),
        {"roles": roles},
    )


def set_active(engine, actor, user_id: uuid.UUID, active: bool) -> None:
    if not isinstance(active, bool):
        raise AdminError(422, "INVALID_REQUEST", "active must be true or false")
    _call(
        engine,
        actor,
        "SELECT admin_set_member_active(:actor, :tenant, :user, :active)",
        {"actor": actor.user_id, "tenant": actor.tenant_id, "user": user_id, "active": active},
        "member.activation_changed",
        str(user_id),
        {"active": active},
    )


def set_password(engine, actor, user_id: uuid.UUID, password) -> None:
    password = _validate_password(password)
    _call(
        engine,
        actor,
        "SELECT admin_set_member_password(:actor, :tenant, :user, :hash)",
        {
            "actor": actor.user_id,
            "tenant": actor.tenant_id,
            "user": user_id,
            "hash": hash_password(password),
        },
        "member.password_reset",
        str(user_id),
        {},
    )
