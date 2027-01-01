/**
 * P6 CRE Matrix export (master plan 6.4, 0c.17 P6-8). Separate from the national
 * export helper in export-download.ts, which is unchanged.
 */
import {
  ApiError,
  buildApiUrl,
  getIdentityHeaders,
  parseApiError,
} from "@/lib/api-client";
import type { CreCondition } from "@/types/api";

const SAFE_SPINE_ID = /^[A-Za-z0-9-]+$/;
const SAFE_CRE_FILENAME = /^cre-[A-Za-z0-9-]+-v\d+\.xlsx$/;

function invalid(): ApiError {
  return new ApiError({
    status: 422,
    code: "VALIDATION_ERROR",
    message: "CRE export failed. Please try again.",
  });
}

export function creReadinessPath(spineId: string): string {
  if (!SAFE_SPINE_ID.test(spineId)) throw invalid();
  return `/api/v1/spines/${spineId}/cre-readiness`;
}

export function buildCreExportUrl(spineId: string): string {
  if (!SAFE_SPINE_ID.test(spineId)) throw invalid();
  return buildApiUrl(`/api/v1/spines/${spineId}/export/cre`);
}

export function creFallbackFilename(
  spineId: string,
  versionNumber: number,
): string {
  const safeId = SAFE_SPINE_ID.test(spineId) ? spineId : "export";
  const n = Number.isFinite(versionNumber)
    ? Math.max(0, Math.trunc(versionNumber))
    : 0;
  return `cre-${safeId}-v${n}.xlsx`;
}

export function parseCreFilename(
  disposition: string | null | undefined,
  fallback: string,
): string {
  const safeFallback = SAFE_CRE_FILENAME.test(fallback)
    ? fallback
    : creFallbackFilename("export", 0);
  if (!disposition) return safeFallback;
  const match =
    /filename="([^"]+)"/i.exec(disposition) ||
    /filename=([^;]+)/i.exec(disposition);
  const raw = (match?.[1] || "").trim();
  return SAFE_CRE_FILENAME.test(raw) ? raw : safeFallback;
}

/** Group conditions by code for display: code, count, and the first message. */
export function summarizeConditions(
  conditions: CreCondition[],
): Array<{ code: string; count: number; message: string }> {
  const byCode = new Map<
    string,
    { code: string; count: number; message: string }
  >();
  for (const condition of conditions) {
    const entry = byCode.get(condition.code);
    if (entry) entry.count += 1;
    else
      byCode.set(condition.code, {
        code: condition.code,
        count: 1,
        message: condition.message,
      });
  }
  return Array.from(byCode.values());
}

const CODE_LABELS: Record<string, string> = {
  VERSION_NOT_EXPORTABLE: "The current version is not approved or published",
  NO_EXPORTABLE_CONCEPTS: "The version has no concept to export",
  CONCEPT_NOT_APPROVED: "Concepts still awaiting SME approval",
  CONCEPT_NOT_RESOLVED: "Concepts not linked to an authoritative USMO",
  K12_SUBJECT_MISSING: "USMO registry records without a K12 Subject",
  K12_SUBJECT_INVALID: "USMO registry records with an inactive K12 Subject",
  DUPLICATE_USMO_ID: "A USMO is used by more than one concept",
  USMO_RETIRED: "Concepts linked to a RETIRED USMO",
  CATALOG_VERSION_WITHDRAWN: "Alignments pinned to a WITHDRAWN catalog version",
  CATALOG_VERSION_DISCARDED: "Alignments pinned to a DISCARDED catalog version",
  CATALOG_VERSION_NOT_ACTIVE:
    "Alignments pinned to a catalog version that is not active",
  CELL_TOO_LONG: "A cell exceeds the Excel limit",
  USMO_DEPRECATED: "Concepts linked to a DEPRECATED USMO",
  CATALOG_VERSION_SUPERSEDED:
    "Alignments pinned to a SUPERSEDED catalog version",
  CATALOG_RETIRED: "Alignments from a RETIRED catalog",
  ALIGNMENT_NOT_APPROVED: "Alignments not approved (excluded)",
  CATALOG_UNBOUND:
    "Alignments from a catalog with no export destination (excluded)",
  CATALOG_KEY_NOT_IN_PROFILE:
    "Alignments with no destination in this profile (excluded)",
  DESTINATION_UNBOUND: "Template columns with no bound catalog (left blank)",
  FIELD_UNRESOLVED: "Template columns awaiting a decision (left blank)",
  VALUE_NOT_EXPORTABLE_IN_PROFILE:
    "Values with no column in this profile (not exported)",
};

export function conditionLabel(code: string): string {
  return CODE_LABELS[code] ?? code;
}

export function creErrorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 401) return "CRE export unavailable";
    if (err.status === 403)
      return "You do not have access to export this Spine.";
    if (err.status === 404) return "Spine not found.";
    if (err.code === "CELL_TOO_LONG")
      return "A cell exceeds the Excel limit of 32,767 characters.";
    if (err.code === "CRE_PROFILE_UNKNOWN")
      return "The requested CRE export profile is not available.";
    if (err.status === 409)
      return "The Spine is not ready for CRE export. Review the blocking items.";
  }
  return "CRE export failed. Please try again.";
}

function triggerBrowserDownload(blob: Blob, filename: string): void {
  const objectUrl = URL.createObjectURL(blob);
  try {
    const anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = filename;
    anchor.rel = "noopener";
    anchor.style.display = "none";
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}

export async function downloadCreExport(opts: {
  spineId: string;
  versionNumber: number;
}): Promise<void> {
  const res = await fetch(buildCreExportUrl(opts.spineId), {
    method: "GET",
    credentials: "include",
    redirect: "error",
    headers: {
      Accept:
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet, application/json",
      ...getIdentityHeaders(),
    },
  });
  if (!res.ok) {
    const requestId =
      res.headers.get("X-Request-ID") || res.headers.get("x-request-id");
    const text = await res.text();
    let parsed: unknown = null;
    try {
      parsed = text ? JSON.parse(text) : null;
    } catch {
      parsed = null;
    }
    throw parseApiError(res.status, parsed, requestId);
  }
  const blob = await res.blob();
  const filename = parseCreFilename(
    res.headers.get("Content-Disposition"),
    creFallbackFilename(opts.spineId, opts.versionNumber),
  );
  triggerBrowserDownload(blob, filename);
}
