import type { SpineStatus, UserRole } from "@/types/api";
import { isEditableStatus } from "@/lib/status";

/** Who may PATCH existing Spine rows. Backend remains authoritative. */
export function canPatchSpineRows(options: {
  role: UserRole | string | null | undefined;
  status: SpineStatus | string;
  userId?: string | null;
  assignedSmeId?: string | null;
  createdBy?: string | null;
}): boolean {
  const { role, status, userId, assignedSmeId, createdBy } = options;
  if (role === "ADMIN") {
    return isEditableStatus(status);
  }
  if (role === "CREATOR") {
    if (!isEditableStatus(status)) return false;
    if (!userId || !createdBy) return false;
    return createdBy === userId;
  }
  if (role === "SME_REVIEWER") {
    if (status !== "IN_REVIEW") return false;
    if (!userId || !assignedSmeId) return false;
    return assignedSmeId === userId;
  }
  return false;
}

/** Create/delete rows: Admin/Creator on editable statuses; assigned SME during IN_REVIEW. */
export function canDeleteSpineRows(options: {
  role: UserRole | string | null | undefined;
  status: SpineStatus | string;
  userId?: string | null;
  assignedSmeId?: string | null;
  createdBy?: string | null;
}): boolean {
  return canPatchSpineRows(options);
}

/** Validate / submit-review remain Creator or Admin on editable statuses. */
export function canRunCreatorRowWorkflow(
  role: UserRole | string | null | undefined,
  status: SpineStatus | string,
): boolean {
  return (role === "CREATOR" || role === "ADMIN") && isEditableStatus(status);
}

/** Who may publish an APPROVED current version. Backend remains authoritative. */
export function canPublishSpine(options: {
  role: UserRole | string | null | undefined;
  status: SpineStatus | string;
  viewingCurrent: boolean;
  versionId?: string | null;
  userId?: string | null;
  assignedSmeId?: string | null;
  createdBy?: string | null;
}): boolean {
  const {
    role,
    status,
    viewingCurrent,
    versionId,
    userId,
    assignedSmeId,
    createdBy,
  } = options;
  if (!viewingCurrent || !versionId || status !== "APPROVED") return false;
  if (role === "ADMIN") return true;
  if (!userId) return false;
  if (role === "CREATOR") return createdBy === userId;
  if (role === "SME_REVIEWER") return assignedSmeId === userId;
  return false;
}
