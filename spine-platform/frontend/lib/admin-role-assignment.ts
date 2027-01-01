import type { CustomRoleBase, CustomRoleItem, UserRole } from "@/types/api";
import { isCustomRoleBase } from "@/lib/admin-role-permissions";

export const SYSTEM_ASSIGNMENT_PREFIX = "system:";
export const CUSTOM_ASSIGNMENT_PREFIX = "custom:";

export type RoleAssignmentSelection =
  | { kind: "system"; role: UserRole }
  | { kind: "custom"; customRoleId: string; baseSystemRole: CustomRoleBase };

export function systemAssignmentValue(role: UserRole): string {
  return `${SYSTEM_ASSIGNMENT_PREFIX}${role}`;
}

export function customAssignmentValue(roleId: string): string {
  return `${CUSTOM_ASSIGNMENT_PREFIX}${roleId}`;
}

export function assignmentValueForUser(
  role: UserRole,
  customRoleId: string | null | undefined,
): string {
  if (customRoleId) return customAssignmentValue(customRoleId);
  return systemAssignmentValue(role);
}

export function parseAssignmentValue(
  value: string,
  customRoles: CustomRoleItem[],
): RoleAssignmentSelection | null {
  if (value.startsWith(SYSTEM_ASSIGNMENT_PREFIX)) {
    const role = value.slice(SYSTEM_ASSIGNMENT_PREFIX.length) as UserRole;
    return { kind: "system", role };
  }
  if (value.startsWith(CUSTOM_ASSIGNMENT_PREFIX)) {
    const customRoleId = value.slice(CUSTOM_ASSIGNMENT_PREFIX.length);
    const match = customRoles.find((item) => item.id === customRoleId);
    if (!match || !isCustomRoleBase(match.base_system_role)) return null;
    return {
      kind: "custom",
      customRoleId,
      baseSystemRole: match.base_system_role,
    };
  }
  return null;
}

/**
 * Maps the combined selector onto the existing S3 PATCH body.
 * System selection omits custom_role_id so S3 clears the overlay.
 * Custom selection sends matching users.role + custom_role_id.
 */
export function userPatchFromAssignment(selection: RoleAssignmentSelection): {
  role: UserRole;
  custom_role_id?: string;
} {
  if (selection.kind === "system") {
    return { role: selection.role };
  }
  return {
    role: selection.baseSystemRole,
    custom_role_id: selection.customRoleId,
  };
}
