import { ApiError } from "@/lib/api-client";
import type {
  CatalogSummary,
  CatalogVersionSummary,
  ConceptAlignment,
  ConceptFinding,
  FindingSeverity,
  SpineStatus,
  UserRole,
  UsmoLifecycleStatus,
  VersionConcept,
} from "@/types/api";

/** Versions whose concepts may be edited (mirrors backend EDITABLE_STATUSES, plan 0c.3). */
export const CONCEPT_EDITABLE_STATUSES: ReadonlyArray<SpineStatus> = [
  "DRAFT",
  "GENERATED",
  "CHANGES_REQUESTED",
];

export const CROSSWALK_DATA_PRESENT = "CROSSWALK_DATA_PRESENT";

/**
 * Column D display. Only a RESOLVED concept has an authoritative USMO ID;
 * PROVISIONAL is never shown as one (P0 amendment A1).
 */
export function usmoIdLabel(
  concept: Pick<VersionConcept, "resolution_status" | "effective">,
): string {
  if (concept.resolution_status === "RESOLVED" && concept.effective.usmo_id)
    return concept.effective.usmo_id;
  return concept.resolution_status === "PROVISIONAL"
    ? "Provisional"
    : "Unresolved";
}

/** Registry text wins for a RESOLVED concept; otherwise the proposed text (E4 precedence). */
export function conceptDisplayText(
  concept: Pick<VersionConcept, "effective">,
): string {
  return concept.effective.text;
}

/**
 * UI mirror of the backend rule: owner CREATOR or ADMIN, editable version.
 * The server remains the authority (crosswalk.edit + spine mutation rule).
 */
export function canEditConcepts(opts: {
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
    CONCEPT_EDITABLE_STATUSES.includes(opts.versionStatus)
  );
}

export const LIFECYCLE_LABEL: Record<UsmoLifecycleStatus, string> = {
  ACTIVE: "Active",
  DEPRECATED: "Deprecated",
  RETIRED: "Retired",
};

/** A DEPRECATED or RETIRED registry link needs a badge; ACTIVE does not. */
export function lifecycleBadge(
  status: UsmoLifecycleStatus | null | undefined,
): string | null {
  if (!status || status === "ACTIVE") return null;
  return LIFECYCLE_LABEL[status];
}

export const SEVERITY_LABEL: Record<FindingSeverity, string> = {
  WARNING: "Warning",
  SME_REVIEW: "SME review",
  INFO: "Info",
};

const SEVERITY_ORDER: Record<FindingSeverity, number> = {
  WARNING: 0,
  SME_REVIEW: 1,
  INFO: 2,
};

/** Warnings first, then SME review items, then information; stable within a severity. */
export function sortFindings(findings: ConceptFinding[]): ConceptFinding[] {
  return findings
    .map((finding, index) => ({ finding, index }))
    .sort(
      (a, b) =>
        SEVERITY_ORDER[a.finding.severity] -
          SEVERITY_ORDER[b.finding.severity] || a.index - b.index,
    )
    .map(({ finding }) => finding);
}

export function findingCounts(
  findings: ConceptFinding[],
): Record<FindingSeverity, number> {
  const counts: Record<FindingSeverity, number> = {
    WARNING: 0,
    SME_REVIEW: 0,
    INFO: 0,
  };
  for (const finding of findings) counts[finding.severity] += 1;
  return counts;
}

/** The part of the field's text a finding points at, when it has a span. */
export function findingExcerpt(
  concept: Pick<VersionConcept, "proposed_text">,
  finding: ConceptFinding,
): string | null {
  if (!finding.span || finding.field !== "proposed_text") return null;
  return (
    concept.proposed_text.slice(finding.span.start, finding.span.end) || null
  );
}

export function isCrosswalkConflict(err: unknown): boolean {
  return (
    err instanceof ApiError &&
    err.status === 409 &&
    err.code === CROSSWALK_DATA_PRESENT
  );
}

export function crosswalkConflictCount(err: unknown): number | null {
  if (!isCrosswalkConflict(err)) return null;
  const details = (err as ApiError).details as
    { concept_count?: unknown } | undefined;
  return typeof details?.concept_count === "number"
    ? details.concept_count
    : null;
}

// ---------------------------------------------------------------------------
// P4 — alignments and review (plan 0c.15)
// ---------------------------------------------------------------------------

export type AlignmentGroup = "NATIONAL" | "STATE" | "INDUSTRY";

export const ALIGNMENT_GROUP_LABEL: Record<AlignmentGroup, string> = {
  NATIONAL: "National and other",
  STATE: "State",
  INDUSTRY: "Industry and credential",
};

const GROUP_ORDER: AlignmentGroup[] = ["NATIONAL", "STATE", "INDUSTRY"];

/**
 * Presentation grouping only (P4-9): from catalog fields, never from catalog
 * keys, export profiles, or provider names.
 */
export function alignmentGroup(
  catalog: Pick<CatalogSummary, "jurisdiction_code" | "catalog_type">,
): AlignmentGroup {
  if (catalog.jurisdiction_code) return "STATE";
  if (
    catalog.catalog_type === "CERTIFICATION" ||
    catalog.catalog_type === "CREDENTIAL"
  )
    return "INDUSTRY";
  return "NATIONAL";
}

export function groupAlignments(
  alignments: ConceptAlignment[],
): Array<[AlignmentGroup, ConceptAlignment[]]> {
  const groups = new Map<AlignmentGroup, ConceptAlignment[]>();
  for (const alignment of alignments) {
    const group = alignmentGroup(alignment.catalog);
    groups.set(group, [...(groups.get(group) || []), alignment]);
  }
  return GROUP_ORDER.filter((group) => groups.has(group)).map((group) => [
    group,
    groups.get(group)!,
  ]);
}

/** A non-ACTIVE pinned catalog version is flagged; the alignment itself stays as recorded. */
export function catalogVersionBadge(
  status: CatalogVersionSummary["status"],
): string | null {
  return status === "ACTIVE"
    ? null
    : status.charAt(0) + status.slice(1).toLowerCase();
}

/** UI mirror of the backend review rule: the assigned SME while IN_REVIEW. */
export function canReviewCrosswalk(opts: {
  role: UserRole | null;
  userId: string | null;
  assignedSmeId: string | null | undefined;
  versionStatus: SpineStatus | undefined;
}): boolean {
  return (
    opts.role === "SME_REVIEWER" &&
    !!opts.userId &&
    opts.assignedSmeId === opts.userId &&
    opts.versionStatus === "IN_REVIEW"
  );
}
