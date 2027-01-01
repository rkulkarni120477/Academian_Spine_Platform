import { toast } from "sonner";
import { ApiError } from "@/lib/api-client";
import { BLOOM_LEVELS, COURSE_LEVELS } from "@/lib/taxonomy";

const FRIENDLY_ERROR_MESSAGES: Record<string, string> = {
  VERSION_NOT_EDITABLE:
    "This spine has moved to a different stage, so that action is no longer available. Refreshing to show the latest status.",
  REVIEW_CONFLICT:
    "This review is no longer in a state that allows that action. Refreshing to show the latest status.",
  VERSION_CONFLICT:
    "Someone else updated this spine while you were working on it. Refreshing to show the latest version.",
  APPROVAL_CONFLICT: "This version has already been approved.",
  APPROVAL_REQUIRED:
    "This version must be approved before it can be published.",
  ALREADY_PUBLISHED: "This version has already been published.",
  PUBLICATION_CONFLICT: "This version has already been published.",
  SME_REQUIRED: "Please assign an SME reviewer before submitting for review.",
  INVALID_SME: "The selected reviewer is not valid for this spine.",
  IMMUTABLE_FIELD: "One of the fields you changed cannot be edited.",
  ROW_NOT_FOUND: "That row no longer exists — it may have been removed.",
  SPINE_ROW_ALREADY_ASSIGNED:
    "One of those skills already belongs to another concept.",
  CONCEPT_MEMBER_NOT_IN_VERSION:
    "Every member skill must come from this version of the spine.",
  CONCEPT_NOT_FOUND:
    "That concept no longer exists — it may have been removed.",
  RESOLUTION_STATUS_INVALID:
    "A concept is RESOLVED only when it is linked to a USMO registry record.",
  USMO_REGISTRY_NOT_ACTIVE:
    "Only ACTIVE USMO registry records can be linked to a concept.",
  USMO_REGISTRY_NOT_FOUND: "That USMO registry record does not exist.",
  K12_SUBJECT_UNKNOWN: "That K12 Subject is not in the loaded vocabulary.",
  COGNITIVE_LEVEL_INVALID: "Choose one of the six cognitive levels.",
  CROSSWALK_DATA_PRESENT:
    "This version has CRE concepts. Confirm the discard to regenerate it.",
  USMO_RETIRE_BLOCKED_BY_USAGE:
    "Concepts in spine versions that are not approved or published still use this USMO, so it cannot be retired.",
  USMO_ID_EXISTS:
    "Some USMO IDs in the file already exist in the registry; nothing was imported.",
  USMO_TEXT_DUPLICATE_ACTIVE:
    "That text matches another ACTIVE USMO registry record.",
  USMO_EDIT_IMPACTS_CONTENT:
    "A change that impacts aligned content is not a correction: deprecate the USMO and import new ones.",
  USMO_REINSTATEMENT_UNAVAILABLE:
    "A retired USMO cannot be reinstated until the USMO authority decision is made.",
  USMO_LIFECYCLE_TRANSITION_INVALID:
    "That lifecycle action is not allowed from the record's current state.",
  USMO_REPLACEMENT_EXISTS: "That replacement link already exists.",
  USMO_REPLACEMENT_CYCLE: "That replacement link would create a cycle.",
  USMO_REPLACEMENT_SOURCE_ACTIVE:
    "An ACTIVE USMO gets replacements only when it is deprecated or retired.",
  USMO_CORRECTION_REQUIRES_ACTIVE: "Only ACTIVE USMO records can be corrected.",
  ALIGNMENT_EXISTS:
    "That concept is already aligned to this item with this alignment type.",
  ALIGNMENT_NOT_FOUND:
    "That alignment no longer exists — it may have been removed.",
  CATALOG_VERSION_NOT_ACTIVE:
    "Alignments may only use items of an ACTIVE catalog version.",
  CATALOG_ITEM_NOT_ALIGNABLE: "That catalog item is not alignable.",
  CATALOG_ITEM_NOT_FOUND: "That catalog item does not exist.",
  REVIEW_STATUS_INVALID: "Choose Proposed, Approved, or Rejected.",
  VERSION_NOT_CLONABLE:
    "Only approved or published versions can be copied into a new version.",
  WORKING_VERSION_EXISTS:
    "This spine already has a version in progress. Finish or approve it first.",
};

export function isNotFoundError(err: unknown): boolean {
  return err instanceof ApiError && err.status === 404;
}

export function friendlyErrorMessage(err: ApiError): string {
  return FRIENDLY_ERROR_MESSAGES[err.code] || err.message;
}

const MAX_LISTED_WARNINGS = 5;

export function humanizeValidationWarning(warning: string): string {
  const duplicateId = /^duplicate ID (.+)$/.exec(warning);
  if (duplicateId) {
    return `${duplicateId[1]} is used by more than one row — course IDs must be unique.`;
  }

  const parts = /^(\S+): (.+)$/.exec(warning);
  if (!parts) return warning;
  const [, rowId, problem] = parts;

  const invalid = /^invalid (\w+) '(.*)'$/.exec(problem);
  if (invalid) {
    const [, field, value] = invalid;
    const shown = value ? `"${value}"` : "a blank value";
    if (field === "Blooms_Level") {
      return `${rowId}: ${shown} is not a valid Bloom level — use one of ${BLOOM_LEVELS.join(", ")}.`;
    }
    if (field === "Course_Level") {
      return `${rowId}: ${shown} is not a valid course level — use one of ${COURSE_LEVELS.join(", ")}.`;
    }
    return `${rowId}: ${shown} is not a valid ${field.replace(/_/g, " ").toLowerCase()}.`;
  }

  if (problem === "empty column(s)") {
    return `${rowId}: one or more columns are blank — every column needs a value.`;
  }
  if (problem === "duplicate skill statement") {
    return `${rowId}: its skill statement is identical to another row's.`;
  }
  if (problem === "non-integer Suggested_Instr_Hours") {
    return `${rowId}: suggested instructional hours must be a whole number.`;
  }
  return warning;
}

function validationWarnings(details: unknown): string[] {
  if (!details || typeof details !== "object") return [];
  const warnings = (details as { warnings?: unknown }).warnings;
  if (!Array.isArray(warnings)) return [];
  return warnings.filter((entry): entry is string => typeof entry === "string");
}

export function handleApiError(
  err: unknown,
  opts?: { onConflictReload?: () => void; redirectToLogin?: () => void },
): void {
  if (!(err instanceof ApiError)) {
    toast.error(err instanceof Error ? err.message : "Unexpected error");
    return;
  }

  if (err.status === 401) {
    toast.error(err.message || "Authentication required");
    opts?.redirectToLogin?.();
    return;
  }
  if (err.status === 403) {
    toast.error(err.message || "Not permitted");
    return;
  }
  if (err.status === 404) {
    toast.error(err.message || "Not found");
    return;
  }
  if (err.status === 409) {
    toast.error(friendlyErrorMessage(err));
    opts?.onConflictReload?.();
    return;
  }
  if (err.status === 422) {
    const warnings = validationWarnings(err.details);
    if (warnings.length > 0) {
      const listed = warnings
        .slice(0, MAX_LISTED_WARNINGS)
        .map(humanizeValidationWarning);
      const hidden = warnings.length - listed.length;
      if (hidden > 0) listed.push(`…and ${hidden} more.`);
      toast.error(
        warnings.length === 1
          ? "Validation failed — 1 issue to fix"
          : `Validation failed — ${warnings.length} issues to fix`,
        { description: listed.join("\n"), style: { whiteSpace: "pre-line" } },
      );
      return;
    }
    const details =
      err.details && typeof err.details === "object"
        ? ` ${JSON.stringify(err.details)}`
        : "";
    toast.error(`${err.message}${details}`);
    return;
  }
  if (err.status === 503) {
    toast.error(err.message || "Service unavailable — retry later");
    return;
  }
  if (err.status >= 500) {
    toast.error(
      err.requestId
        ? `Server error (${err.requestId}): ${err.message}`
        : err.message || "Server error",
    );
    return;
  }
  toast.error(err.message);
}
