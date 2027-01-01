export const queryKeys = {
  me: ["me"] as const,
  dashboardMetrics: (filter: Record<string, unknown> = {}) =>
    ["dashboard-metrics", filter] as const,
  spines: (filters: Record<string, unknown> = {}) =>
    ["spines", filters] as const,
  unpackActivity: ["unpack-activity"] as const,
  spine: (spineId: string) => ["spine", spineId] as const,
  version: (spineId: string, versionId: string) =>
    ["version", spineId, versionId] as const,
  versions: (spineId: string) => ["versions", spineId] as const,
  rows: (spineId: string, versionId: string) =>
    ["rows", spineId, versionId] as const,
  rowHistory: (spineId: string, versionId: string, rowId: string) =>
    ["row-history", spineId, versionId, rowId] as const,
  sources: (spineId: string) => ["sources", spineId] as const,
  sourceCrawl: (spineId: string, sourceKey: string) =>
    ["source-crawl", spineId, sourceKey] as const,
  crawlSummary: (spineId: string) => ["crawl-summary", spineId] as const,
  evidence: (spineId: string) => ["evidence", spineId] as const,
  sourceEvidence: (sourceId: string) => ["source-evidence", sourceId] as const,
  reviewByVersion: (spineId: string, versionId: string) =>
    ["review", spineId, versionId] as const,
  review: (reviewId: string) => ["review", reviewId] as const,
  reviewComments: (reviewId: string) => ["review-comments", reviewId] as const,
  assignedReviews: ["assigned-reviews"] as const,
  generation: (generationId: string) => ["generation", generationId] as const,
  activeGeneration: (spineId: string, generationId: string) =>
    ["active-generation", spineId, generationId] as const,
  smeUsers: ["users", { role: "SME_REVIEWER" }] as const,
  adminUsers: (filters: Record<string, unknown> = {}) =>
    ["admin-users", filters] as const,
  adminUser: (userId: string) => ["admin-user", userId] as const,
  adminRoles: ["admin-roles"] as const,
  adminRole: (roleId: string) => ["admin-role", roleId] as const,
  adminPermissions: ["admin-permissions"] as const,
  adminAIUsage: (filters: Record<string, unknown> = {}) =>
    ["admin-ai-usage", filters] as const,
  adminAIUsageJob: (jobId: string) => ["admin-ai-usage-job", jobId] as const,
  adminObservability: (filters: Record<string, unknown> = {}) =>
    ["admin-observability", filters] as const,
  concepts: (spineId: string, versionId: string) =>
    ["concepts", spineId, versionId] as const,
  catalogs: (filters: Record<string, unknown> = {}) =>
    ["catalogs", filters] as const,
  librarySources: (filters: Record<string, unknown> = {}) =>
    ["library-sources", filters] as const,
  librarySource: (sourceId: string) => ["library-source", sourceId] as const,
  catalog: (catalogId: string) => ["catalog", catalogId] as const,
  catalogVersions: (catalogId: string) =>
    ["catalog-versions", catalogId] as const,
  catalogItems: (versionId: string, offset: number) =>
    ["catalog-items", versionId, offset] as const,
  usmoRegistry: (filters: Record<string, unknown> = {}) =>
    ["usmo-registry", filters] as const,
  usmoRegistryEntry: (entryId: string) =>
    ["usmo-registry-entry", entryId] as const,
  k12Subjects: ["k12-subjects"] as const,
  alignments: (spineId: string, versionId: string) =>
    ["alignments", spineId, versionId] as const,
  alignmentCandidates: (
    spineId: string,
    versionId: string,
    filters: Record<string, unknown> = {},
  ) => ["alignment-candidates", spineId, versionId, filters] as const,
  creReadiness: (spineId: string) => ["cre-readiness", spineId] as const,
  crosswalkJob: (jobId: string) => ["crosswalk-job", jobId] as const,
  inputGeneratorJob: (jobId: string) => ["input-generator-job", jobId] as const,
};

/** OD-1H-006 polling interval: 2s for first 60s, then 5s. */
export function generationPollIntervalMs(elapsedMs: number): number {
  return elapsedMs < 60_000 ? 2_000 : 5_000;
}

export const GENERATION_MAX_POLL_MS = 15 * 60 * 1000;
