import type { Role, VersionStatus } from "@/lib/types";

/**
 * UI visibility only. The backend is the authority: it re-checks every action, including
 * SME assignment and the creator-owns-spine rule. A hidden button is never a security control.
 *
 * Mirrors backend/app/services/spine/authoring.py and review.py:
 * - CREATOR and ADMIN write spines, rows, clones, SME assignment, submission and publish.
 * - SME_REVIEWER requests changes and approves, only on versions assigned to them.
 * - VIEWER reads, but cannot run validation.
 */

const WRITER_ROLES: readonly Role[] = ["CREATOR", "ADMIN"];
const WRITABLE_STATUSES: readonly VersionStatus[] = [
  "DRAFT",
  "GENERATED",
  "CHANGES_REQUESTED",
];
const EXPORTABLE_STATUSES: readonly VersionStatus[] = ["APPROVED", "PUBLISHED"];

export function isWriter(role: Role | undefined): boolean {
  return role !== undefined && WRITER_ROLES.includes(role);
}

export function canCreateSpine(role: Role | undefined): boolean {
  return isWriter(role);
}

export function canEditRows(
  role: Role | undefined,
  status: VersionStatus,
): boolean {
  return isWriter(role) && WRITABLE_STATUSES.includes(status);
}

export function canCloneVersion(role: Role | undefined): boolean {
  return isWriter(role);
}

export function canViewValidation(role: Role | undefined): boolean {
  return role !== undefined && role !== "VIEWER";
}

export function canAssignSme(
  role: Role | undefined,
  status: VersionStatus,
): boolean {
  return isWriter(role) && status !== "PUBLISHED" && status !== "APPROVED";
}

export function canSubmitForReview(
  role: Role | undefined,
  status: VersionStatus,
): boolean {
  return isWriter(role) && WRITABLE_STATUSES.includes(status);
}

export function canRequestChanges(
  role: Role | undefined,
  status: VersionStatus,
): boolean {
  return role === "SME_REVIEWER" && status === "IN_REVIEW";
}

export function canApprove(
  role: Role | undefined,
  status: VersionStatus,
): boolean {
  return role === "SME_REVIEWER" && status === "IN_REVIEW";
}

export function canPublish(
  role: Role | undefined,
  status: VersionStatus,
): boolean {
  return isWriter(role) && status === "APPROVED";
}

export function canExport(status: VersionStatus): boolean {
  return EXPORTABLE_STATUSES.includes(status);
}

export function canManageLibrary(role: Role | undefined): boolean {
  return isWriter(role);
}

/** The review queue is served to SME reviewers (their assignments) and admins (all). */
export function canViewReviewQueue(role: Role | undefined): boolean {
  return role === "SME_REVIEWER" || role === "ADMIN";
}

/** Generation is requested by writers only; the backend re-checks the spine owner rule. */
export function canRequestGeneration(role: Role | undefined): boolean {
  return isWriter(role);
}
