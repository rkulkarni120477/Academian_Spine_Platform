/** Maps real worker `stage` strings to UI step chrome. No timers. No fake progress. */

export const GENERATION_UI_STEPS = [
  "Queued",
  "Claimed — preparing generation",
  "Dispatching generation calls",
  "Merging and renumbering IDs...",
  "Running mechanical self-check...",
] as const;

export type GenerationStepResolution = {
  currentIndex: number;
  currentLabel: string;
  unmapped: boolean;
};

export function resolveGenerationStep(
  stage: string | null | undefined,
): GenerationStepResolution {
  const raw = (stage || "").trim();
  if (!raw || raw === "Queued") {
    return { currentIndex: 0, currentLabel: raw || "Queued", unmapped: false };
  }
  if (
    raw.startsWith("Claimed") ||
    raw.startsWith("Reading") ||
    raw.startsWith("Generating certificate")
  ) {
    return { currentIndex: 1, currentLabel: raw, unmapped: false };
  }
  if (raw.startsWith("Dispatching") || raw.startsWith("Generating")) {
    return { currentIndex: 2, currentLabel: raw, unmapped: false };
  }
  if (raw.startsWith("Merging")) {
    return { currentIndex: 3, currentLabel: raw, unmapped: false };
  }
  if (raw.startsWith("Running mechanical")) {
    return { currentIndex: 4, currentLabel: raw, unmapped: false };
  }
  if (raw === "Done") {
    return {
      currentIndex: GENERATION_UI_STEPS.length,
      currentLabel: raw,
      unmapped: false,
    };
  }
  if (raw === "Error") {
    return { currentIndex: -1, currentLabel: raw, unmapped: false };
  }
  return { currentIndex: -1, currentLabel: raw, unmapped: true };
}

const PROGRESS_MILESTONES = [0, 5, 10, 72, 80, 100] as const;
const WRITING_MILESTONE = 10;
const WRITING_EASE_MS = 60_000;
const DEFAULT_EASE_MS = 10_000;

export function easedGenerationProgress(
  reported: number,
  msSinceReported: number,
): number {
  const base = Math.min(100, Math.max(0, reported));
  const next = PROGRESS_MILESTONES.find((milestone) => milestone > base);
  if (next === undefined) return Math.floor(base);
  const ceiling = next - 2;
  if (ceiling <= base) return Math.floor(base);
  const easeMs = base === WRITING_MILESTONE ? WRITING_EASE_MS : DEFAULT_EASE_MS;
  const fraction = 1 - Math.exp(-Math.max(0, msSinceReported) / easeMs);
  return Math.floor(base + (ceiling - base) * fraction);
}

export function canEnqueueGeneration(role: string | null | undefined): boolean {
  return role === "CREATOR" || role === "ADMIN";
}

export interface GenerateButtonState {
  label: "Generate" | "Regenerate";
  enabled: boolean;
  disabledReason: string | null;
}

export function generateButtonState({
  spineStatus,
  versionStatuses,
  hasRows,
  enrichmentStatus,
}: {
  spineStatus: string | null | undefined;
  versionStatuses: readonly string[];
  hasRows: boolean;
  enrichmentStatus?: string | null;
}): GenerateButtonState {
  const hasGeneration =
    hasRows ||
    versionStatuses.some(
      (status) => status !== "DRAFT" && status !== "GENERATING",
    );
  const inReview =
    spineStatus === "IN_REVIEW" || versionStatuses.includes("IN_REVIEW");
  const label = hasGeneration ? "Regenerate" : "Generate";
  if (inReview) {
    return {
      label,
      enabled: false,
      disabledReason: "Unavailable while a version is in SME review.",
    };
  }
  if (enrichmentStatus === "running") {
    return {
      label,
      enabled: false,
      disabledReason: "Unavailable while the enhancer is running.",
    };
  }
  if (
    hasGeneration &&
    !["GENERATED", "CHANGES_REQUESTED", "APPROVED"].includes(spineStatus ?? "")
  ) {
    return {
      label,
      enabled: false,
      disabledReason:
        "Available when the spine is Generated, Changes Requested or Approved.",
    };
  }
  return { label, enabled: true, disabledReason: null };
}

export interface EnrichButtonState {
  visible: boolean;
  enabled: boolean;
  disabledReason: string | null;
}

const ENRICH_STATUSES = ["GENERATED", "CHANGES_REQUESTED"];

/** K12 only. Re-reads the standards, rebuilds the rows, and writes the USMOs again. */
export function enrichButtonState({
  outputProfile,
  spineStatus,
  versionStatuses,
  enrichmentStatus,
  hasRows,
  viewingCurrent,
  canEnqueue,
}: {
  outputProfile: string | null | undefined;
  spineStatus: string | null | undefined;
  versionStatuses: readonly string[];
  enrichmentStatus: string | null | undefined;
  hasRows: boolean;
  viewingCurrent: boolean;
  canEnqueue: boolean;
}): EnrichButtonState {
  const visible =
    outputProfile === "k12-usmo-v2" && canEnqueue && viewingCurrent;
  if (!visible) return { visible: false, enabled: false, disabledReason: null };
  if (!hasRows) {
    return {
      visible,
      enabled: false,
      disabledReason: "Generate the spine before running the enhancer.",
    };
  }
  if (enrichmentStatus === "running" || spineStatus === "GENERATING") {
    return {
      visible,
      enabled: false,
      disabledReason: "The enhancer is already running.",
    };
  }
  if (spineStatus === "IN_REVIEW" || versionStatuses.includes("IN_REVIEW")) {
    return {
      visible,
      enabled: false,
      disabledReason: "Unavailable while a version is in SME review.",
    };
  }
  if (!ENRICH_STATUSES.includes(spineStatus ?? "")) {
    return {
      visible,
      enabled: false,
      disabledReason:
        "Available when the spine is Generated or Changes Requested.",
    };
  }
  return { visible, enabled: true, disabledReason: null };
}
