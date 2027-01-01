import { toast } from "sonner";
import {
  ApiError,
  buildApiUrl,
  getIdentityHeaders,
  parseApiError,
} from "@/lib/api-client";

export type ExportFormat = "csv" | "xlsx";

const SAFE_SPINE_ID = /^[A-Za-z0-9-]+$/;
const SAFE_EXPORT_FILENAME = /^spine-[A-Za-z0-9-]+-v\d+\.(csv|xlsx)$/;

export function isExportFormat(value: string): value is ExportFormat {
  return value === "csv" || value === "xlsx";
}

export function buildExportRequestUrl(
  spineId: string,
  format: ExportFormat,
): string {
  if (!isExportFormat(format)) {
    throw new ApiError({
      status: 422,
      code: "VALIDATION_ERROR",
      message: "Export failed. Please try again.",
    });
  }
  if (!SAFE_SPINE_ID.test(spineId)) {
    throw new ApiError({
      status: 422,
      code: "VALIDATION_ERROR",
      message: "Export failed. Please try again.",
    });
  }
  return buildApiUrl(`/api/v1/spines/${spineId}/export`, { format });
}

export function exportFallbackFilename(
  spineId: string,
  versionNumber: number,
  format: ExportFormat,
): string {
  const ext = format === "xlsx" ? "xlsx" : "csv";
  const safeId = SAFE_SPINE_ID.test(spineId) ? spineId : "export";
  const n = Number.isFinite(versionNumber)
    ? Math.max(0, Math.trunc(versionNumber))
    : 0;
  return `spine-${safeId}-v${n}.${ext}`;
}

export function parseExportFilename(
  disposition: string | null | undefined,
  fallback: string,
  format: ExportFormat,
): string {
  if (
    !SAFE_EXPORT_FILENAME.test(fallback) ||
    !fallback.endsWith(`.${format}`)
  ) {
    return exportFallbackFilename("export", 0, format);
  }
  if (!disposition) return fallback;

  const star = /filename\*=(?:UTF-8'')?([^;]+)/i.exec(disposition);
  const quoted = /filename="([^"]+)"/i.exec(disposition);
  const unquoted = /filename=([^;]+)/i.exec(disposition);
  const raw = (star?.[1] || quoted?.[1] || unquoted?.[1] || "").trim();
  if (!raw) return fallback;

  let decoded = raw;
  try {
    decoded = decodeURIComponent(raw.replace(/^["']|["']$/g, ""));
  } catch {
    return fallback;
  }

  if (
    decoded.includes("/") ||
    decoded.includes("\\") ||
    decoded.includes("..") ||
    decoded.includes("\0") ||
    decoded.includes("\n") ||
    decoded.includes("\r")
  ) {
    return fallback;
  }

  if (!SAFE_EXPORT_FILENAME.test(decoded) || !decoded.endsWith(`.${format}`)) {
    return fallback;
  }

  return decoded;
}

export function triggerBrowserDownload(blob: Blob, filename: string): void {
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

async function parseErrorResponse(res: Response): Promise<ApiError> {
  const requestId =
    res.headers.get("X-Request-ID") || res.headers.get("x-request-id");
  const text = await res.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = null;
    }
  }
  return parseApiError(res.status, parsed, requestId);
}

export async function downloadSpineExport(opts: {
  spineId: string;
  format: ExportFormat;
  versionNumber: number;
}): Promise<void> {
  const format = opts.format;
  if (!isExportFormat(format)) {
    throw new ApiError({
      status: 422,
      code: "VALIDATION_ERROR",
      message: "Export failed. Please try again.",
    });
  }

  const url = buildExportRequestUrl(opts.spineId, format);
  const res = await fetch(url, {
    method: "GET",
    credentials: "include",
    redirect: "error",
    headers: {
      Accept:
        "text/csv, application/vnd.openxmlformats-officedocument.spreadsheetml.sheet, application/json",
      ...getIdentityHeaders(),
    },
  });

  if (!res.ok) {
    throw await parseErrorResponse(res);
  }

  const blob = await res.blob();
  const fallback = exportFallbackFilename(
    opts.spineId,
    opts.versionNumber,
    format,
  );
  const filename = parseExportFilename(
    res.headers.get("Content-Disposition"),
    fallback,
    format,
  );
  triggerBrowserDownload(blob, filename);
}

export function handleExportError(err: unknown): void {
  if (err instanceof ApiError) {
    if (err.status === 401) {
      toast.error("Export unavailable");
      return;
    }
    if (err.status === 403) {
      toast.error("You do not have access to export this Spine.");
      return;
    }
    if (err.status === 409) {
      toast.error(
        "Export is available only after the Spine is approved/published.",
      );
      return;
    }
    toast.error("Export failed. Please try again.");
    return;
  }
  toast.error("Export failed. Please try again.");
}
