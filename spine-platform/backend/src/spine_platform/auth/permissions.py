"""Frozen reference catalogue, with tenant membership as the system-role authority."""

import json
import uuid
from dataclasses import dataclass
from importlib.resources import files

CATALOGUE = json.loads(files(__package__).joinpath("capabilities.json").read_text())
KNOWN = frozenset(row["code"] for row in CATALOGUE)
DENIED_CUSTOM = frozenset(
    {
        "users.list_sme_directory",
        "spines.assign_sme",
        "spines.publish",
        "spines.delete",
    }
)


def system_capabilities(role: str) -> frozenset[str]:
    return frozenset(row["code"] for row in CATALOGUE if role in row["roles"])


def custom_capabilities(role: str, base: str, assigned, active: bool) -> frozenset[str]:
    if not active or role != base or base not in {"CREATOR", "SME_REVIEWER", "VIEWER"}:
        return frozenset()
    return frozenset(assigned) & frozenset(
        code
        for code in system_capabilities(base)
        if not code.startswith("admin.") and code not in DENIED_CUSTOM
    )


@dataclass(frozen=True)
class Actor:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    tenant_slug: str
    name: str
    email: str
    role: str
    capabilities: frozenset[str]
    # A member may hold several tenant roles. `role` is the primary (highest) one, for display.
    roles: frozenset[str] = None
    is_platform_admin: bool = False

    def __post_init__(self):
        if self.roles is None:
            object.__setattr__(self, "roles", frozenset({self.role}))


def can_read_spine(
    actor: Actor, *, tenant_id, owner_id, assigned_sme_id, status, previously_reviewed=False
):
    if tenant_id != actor.tenant_id or "spines.read" not in actor.capabilities:
        return False
    return (
        "ADMIN" in actor.roles
        or ("CREATOR" in actor.roles and owner_id == actor.user_id)
        or ("VIEWER" in actor.roles and status == "PUBLISHED")
        or (
            "SME_REVIEWER" in actor.roles
            and status != "DRAFT"
            and (assigned_sme_id == actor.user_id or previously_reviewed)
        )
    )


def can_mutate_spine(actor: Actor, *, tenant_id, owner_id, assigned_sme_id=None, patch_rows=False):
    if tenant_id != actor.tenant_id or "spines.mutate_content" not in actor.capabilities:
        return False
    return (
        "ADMIN" in actor.roles
        or ("CREATOR" in actor.roles and owner_id == actor.user_id)
        or (patch_rows and "SME_REVIEWER" in actor.roles and assigned_sme_id == actor.user_id)
    )


def can_decide_review(actor: Actor, *, tenant_id, reviewer_id):
    return (
        tenant_id == actor.tenant_id
        and "reviews.decide" in actor.capabilities
        and "SME_REVIEWER" in actor.roles
        and reviewer_id == actor.user_id
    )


def can_read_review(actor: Actor, *, tenant_id, owner_id, reviewer_id, status):
    return (
        tenant_id == actor.tenant_id
        and "reviews.read" in actor.capabilities
        and (
            "ADMIN" in actor.roles
            or ("CREATOR" in actor.roles and owner_id == actor.user_id)
            or ("SME_REVIEWER" in actor.roles and reviewer_id == actor.user_id)
            or ("VIEWER" in actor.roles and status in {"APPROVED", "PUBLISHED"})
        )
    )
