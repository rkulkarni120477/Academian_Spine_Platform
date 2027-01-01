import type { SpineStatus, UserRole } from "@/types/api";
import { EDITABLE_SPINE_STATUSES } from "@/types/api";

const STATUS_LABELS: Record<SpineStatus, string> = {
  DRAFT: "Draft",
  GENERATING: "Generating",
  GENERATED: "Generated",
  IN_REVIEW: "In SME Review",
  CHANGES_REQUESTED: "Changes Requested",
  APPROVED: "Approved",
  PUBLISHED: "Published",
};

export function formatSpineStatus(status: SpineStatus | string): string {
  return STATUS_LABELS[status as SpineStatus] || String(status);
}

/** Every Spine status, in a stable display order — shared by the Spines
 * list and Dashboard Recent Spines status filters. */
export const ALL_SPINE_STATUSES: SpineStatus[] = [
  "DRAFT",
  "GENERATING",
  "GENERATED",
  "IN_REVIEW",
  "CHANGES_REQUESTED",
  "APPROVED",
  "PUBLISHED",
];

/** SME Reviewer accounts never see DRAFT spines. */
export function spineStatusesForRole(
  role: UserRole | null | undefined,
): SpineStatus[] {
  if (role === "SME_REVIEWER") {
    return ALL_SPINE_STATUSES.filter((status) => status !== "DRAFT");
  }
  return ALL_SPINE_STATUSES;
}

export function isEditableStatus(status: SpineStatus | string): boolean {
  return EDITABLE_SPINE_STATUSES.includes(status as SpineStatus);
}

/** Export stays available in every workflow status. A missing version is handled by the menu. */
// eslint-disable-next-line @typescript-eslint/no-unused-vars -- kept so call sites pass the status
export function isExportableStatus(_status: SpineStatus | string): boolean {
  return true;
}

const REGENERABLE_SPINE_STATUSES: SpineStatus[] = [
  "GENERATED",
  "CHANGES_REQUESTED",
  "APPROVED",
];

export function isRegenerableStatus(status: SpineStatus | string): boolean {
  return REGENERABLE_SPINE_STATUSES.includes(status as SpineStatus);
}

export function isTerminalGeneration(status: string): boolean {
  return status === "COMPLETED" || status === "FAILED";
}

export function isActiveGeneration(status: string): boolean {
  return status === "PENDING" || status === "PROCESSING";
}
