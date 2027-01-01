import type { SpineStatus, UserRole } from "@/types/api";

/** Versions that can be copied into a new version (plan 0c.16). */
export const CLONABLE_STATUSES: ReadonlyArray<SpineStatus> = [
  "APPROVED",
  "PUBLISHED",
];

/**
 * UI mirror of the backend rule: the owner CREATOR or ADMIN may clone an
 * APPROVED or PUBLISHED version. The server remains the authority (it also
 * refuses when a working version already exists).
 */
export function canCloneVersion(opts: {
  role: UserRole | null;
  userId: string | null;
  spineCreatedBy: string | undefined;
  versionStatus: SpineStatus | undefined;
}): boolean {
  const allowed =
    opts.role === "ADMIN" ||
    (opts.role === "CREATOR" &&
      !!opts.userId &&
      opts.spineCreatedBy === opts.userId);
  return (
    allowed &&
    !!opts.versionStatus &&
    CLONABLE_STATUSES.includes(opts.versionStatus)
  );
}
