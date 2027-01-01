import type {
  CustomRoleBase,
  PermissionCatalogueItem,
  UserRole,
} from "@/types/api";

/** Allowed custom-role bases. ADMIN is never a base (BD-04). */
export const CUSTOM_ROLE_ALLOWED_BASES: readonly CustomRoleBase[] = [
  "CREATOR",
  "SME_REVIEWER",
  "VIEWER",
];

/**
 * BD-06 permanently non-assignable codes. Not a permission catalogue —
 * a deny-list applied to GET /admin/permissions rows. Server remains
 * authoritative.
 */
export const BD06_NON_GRANTABLE: readonly string[] = [
  "admin.users.*",
  "admin.roles.read",
  "admin.roles.manage",
  "admin.permissions.read",
  "admin.ai_usage.read",
  "admin.observability.read",
  "users.list_sme_directory",
  "spines.assign_sme",
  "spines.publish",
  "spines.delete",
];

const SYSTEM_ROLE_NAME_BLOCKLIST = new Set([
  "creator",
  "sme_reviewer",
  "admin",
  "viewer",
]);

export type PermissionClass = "grantable" | "outside_base" | "never_grantable";

export function isAdminCapability(code: string): boolean {
  return code.startsWith("admin.");
}

export function isReservedSystemRoleName(name: string): boolean {
  return SYSTEM_ROLE_NAME_BLOCKLIST.has(name.trim().toLowerCase());
}

export function isCustomRoleBase(value: string): value is CustomRoleBase {
  return (CUSTOM_ROLE_ALLOWED_BASES as readonly string[]).includes(value);
}

export function classifyPermission(
  item: PermissionCatalogueItem,
  base: CustomRoleBase,
): PermissionClass {
  if (isAdminCapability(item.code) || BD06_NON_GRANTABLE.includes(item.code)) {
    return "never_grantable";
  }
  if (item.roles.includes(base)) {
    return "grantable";
  }
  return "outside_base";
}

export function isGrantableToCustomRole(
  item: PermissionCatalogueItem,
  base: CustomRoleBase,
): boolean {
  return classifyPermission(item, base) === "grantable";
}

/** Keep only catalogue codes that remain grantable for the new base. */
export function retainGrantablePermissions(
  selected: string[],
  catalogue: PermissionCatalogueItem[],
  base: CustomRoleBase,
): string[] {
  if (catalogue.length === 0) return selected;
  const byCode = new Map(catalogue.map((item) => [item.code, item]));
  return selected.filter((code) => {
    const item = byCode.get(code);
    return item ? isGrantableToCustomRole(item, base) : false;
  });
}

export function groupPermissionsByPrefix(
  items: PermissionCatalogueItem[],
): { prefix: string; items: PermissionCatalogueItem[] }[] {
  const groups = new Map<string, PermissionCatalogueItem[]>();
  for (const item of items) {
    const prefix = item.code.includes(".")
      ? item.code.split(".")[0]
      : item.code;
    const list = groups.get(prefix) ?? [];
    list.push(item);
    groups.set(prefix, list);
  }
  return Array.from(groups.entries()).map(([prefix, groupItems]) => ({
    prefix,
    items: groupItems,
  }));
}

export function systemRoleLabel(role: UserRole | string): string {
  if (role === "ADMIN") return "Product Admin";
  if (role === "SME_REVIEWER") return "SME Reviewer";
  if (role === "CREATOR") return "Creator";
  if (role === "VIEWER") return "Viewer";
  return role;
}

const PERMISSION_GROUP_LABELS: Record<string, string> = {
  identity: "Account",
  users: "Users",
  spines: "Spines",
  sources: "Sources",
  generation: "AI generation",
  reviews: "Reviews",
  catalogs: "Catalogs",
  usmo_registry: "USMO registry",
  crosswalk: "Crosswalk",
};

const PERMISSION_DISPLAY: Record<
  string,
  { label: string; description: string }
> = {
  "identity.read_self": {
    label: "View own account",
    description: "See their own name, email and role.",
  },
  "users.list_sme_directory": {
    label: "See SME reviewers",
    description:
      "See the list of SME reviewers when sending a spine for review.",
  },
  "spines.create": {
    label: "Create spines",
    description: "Start a new career spine.",
  },
  "spines.list_*": {
    label: "See the spines list",
    description: "Browse the spines they are allowed to see.",
  },
  "spines.read": {
    label: "Open spines",
    description: "View a spine, its versions and its rows.",
  },
  "spines.mutate_content": {
    label: "Edit spine rows",
    description:
      "Change or delete rows while a spine is open for editing or in review.",
  },
  "spines.assign_sme": {
    label: "Assign an SME reviewer",
    description: "Choose who reviews a spine.",
  },
  "spines.publish": {
    label: "Publish spines",
    description: "Publish a spine once it is approved.",
  },
  "spines.delete": {
    label: "Delete spines",
    description: "Permanently remove a spine in any status.",
  },
  "sources.mutate": {
    label: "Manage sources",
    description: "Add, upload and remove source documents.",
  },
  "sources.read": {
    label: "View sources",
    description: "See the sources and evidence behind a spine.",
  },
  "generation.enqueue": {
    label: "Generate spines",
    description: "Start AI generation for a spine.",
  },
  "generation.retry": {
    label: "Retry generation",
    description: "Run a failed generation again.",
  },
  "generation.read_status": {
    label: "See generation progress",
    description: "Watch the progress of a running generation.",
  },
  "reviews.list_assigned": {
    label: "See assigned reviews",
    description: "View the list of reviews assigned to them.",
  },
  "reviews.read": {
    label: "Open reviews",
    description: "View a review and its comments.",
  },
  "reviews.decide": {
    label: "Review and decide",
    description: "Comment, request changes or approve as the assigned SME.",
  },
  "catalogs.read": {
    label: "View catalogs",
    description: "See catalogs, their versions and items.",
  },
  "usmo_registry.read": {
    label: "View USMO registry",
    description: "Search and view USMO records and K12 subjects.",
  },
  "crosswalk.edit": {
    label: "Edit crosswalk",
    description:
      "Add, change and remove concepts and their catalog alignments.",
  },
  "crosswalk.review": {
    label: "Review crosswalk",
    description: "Approve or reject concepts and alignments during review.",
  },
};

export function permissionGroupLabel(prefix: string): string {
  return PERMISSION_GROUP_LABELS[prefix] ?? prefix.replace(/_/g, " ");
}

export function permissionDisplay(item: PermissionCatalogueItem): {
  label: string;
  description: string;
} {
  return (
    PERMISSION_DISPLAY[item.code] ?? {
      label: item.code,
      description: item.description,
    }
  );
}
