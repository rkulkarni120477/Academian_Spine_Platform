"""Resolve verified subjects through tenant-scoped PostgreSQL membership lookups."""

import re
import uuid

import sqlalchemy as sa

from spine_platform.db.session import TenantContext, TenantSession

from .permissions import Actor, custom_capabilities, system_capabilities
from .tokens import InvalidIdentity


class TenantDenied(Exception):
    pass


class AuthService:
    def __init__(self, config, verifier, engine):
        self.config, self.verifier, self.engine = config, verifier, engine

    def authenticate(self, token, *, host, tenant_header):
        identity = self.verifier.verify(token)
        # Forwarded-Host, cookies, dev headers and claimed roles are deliberately unused.
        slug = None
        if host != self.config.api_host:
            suffix = "." + self.config.tenant_domain
            if not host.endswith(suffix):
                raise TenantDenied()
            slug = host[: -len(suffix)]
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
                raise TenantDenied()
        selected = None
        if tenant_header is not None:
            try:
                selected = uuid.UUID(tenant_header)
            except (ValueError, TypeError, AttributeError) as exc:
                raise TenantDenied() from exc
            if selected not in identity.tenant_ids:
                raise TenantDenied()
        elif slug is None:
            raise TenantDenied()
        candidates = (selected,) if selected else identity.tenant_ids
        for tenant in candidates:
            with TenantSession(self.engine, scope=TenantContext(tenant)) as session:
                # Only the API login may resolve browser identities; not the worker/approver.
                if not session.scalar(
                    sa.text("SELECT pg_has_role(current_user,'spine_api','MEMBER')")
                ):
                    raise RuntimeError("API authentication requires the API database role")
                row = (
                    session.execute(
                        sa.text("""
                    SELECT u.id,u.name,u.email,m.role,t.slug FROM users u
                    JOIN tenant_memberships m ON m.user_id=u.id
                    JOIN tenants t ON t.id=m.tenant_id
                    WHERE u.cognito_sub=:subject AND u.is_active AND m.is_active
                      AND t.is_active AND t.id=:tenant
                """),
                        {"subject": identity.subject, "tenant": tenant},
                    )
                    .mappings()
                    .one_or_none()
                )
                if row is None or (slug is not None and row["slug"] != slug):
                    continue
                if not session.scalar(
                    sa.text("SELECT public.cognito_session_active(:sub,:hash)"),
                    {"sub": identity.subject, "hash": identity.family_hash},
                ):
                    raise InvalidIdentity()
                capabilities = self._capabilities(session, row["id"], row["role"])
                return Actor(
                    row["id"],
                    tenant,
                    row["slug"],
                    row["name"],
                    row["email"],
                    row["role"],
                    capabilities,
                ), identity
        raise TenantDenied()

    @staticmethod
    def _capabilities(session, user_id, role):
        assignment = (
            session.execute(
                sa.text("""
            SELECT a.is_active AS assignment_active,r.is_active AS role_active,
                   r.base_system_role::text AS base,r.id
            FROM custom_role_assignments a
            LEFT JOIN custom_roles r ON r.id=a.custom_role_id AND r.tenant_id=a.tenant_id
            WHERE a.user_id=:user
        """),
                {"user": user_id},
            )
            .mappings()
            .one_or_none()
        )
        if assignment is None:
            return system_capabilities(role)
        codes = session.scalars(
            sa.text("""
            SELECT permission_code FROM custom_role_permissions WHERE custom_role_id=:role
        """),
            {"role": assignment["id"]},
        ).all()
        return custom_capabilities(
            role,
            assignment["base"],
            codes,
            assignment["assignment_active"] and assignment["role_active"],
        )

    def logout(self, actor, identity):
        with TenantSession(
            self.engine, scope=TenantContext(actor.tenant_id, actor.user_id)
        ) as session:
            session.execute(
                sa.text("SELECT public.revoke_cognito_session(:sub,:hash)"),
                {"sub": identity.subject, "hash": identity.family_hash},
            )
            session.commit()
