/** Client helpers for multi-URL standards inputs (create spine). */

const MAX_URLS = 10;
const MAX_FILES = 10;
export const MAX_SOURCE_PDF_BYTES = 25 * 1024 * 1024;

export const SOURCE_FILE_ACCEPT = [
  ".pdf",
  ".docx",
  ".rtf",
  ".txt",
  ".xlsx",
  "application/pdf",
  "application/x-pdf",
  "application/rtf",
  "text/rtf",
  "text/plain",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
].join(",");

const SOURCE_FILE_TYPES: Record<string, string[]> = {
  pdf: ["application/pdf", "application/x-pdf", "application/octet-stream"],
  docx: [
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/octet-stream",
  ],
  rtf: [
    "application/rtf",
    "text/rtf",
    "application/msword",
    "application/octet-stream",
  ],
  txt: ["text/plain", "application/octet-stream"],
  xlsx: [
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/octet-stream",
  ],
};

export const SOURCE_FILE_MESSAGE =
  "Choose a PDF, Word (.docx), RTF, text (.txt), or Excel (.xlsx) file.";

/** Drop surrounding quotes from a pasted URL (`"https://..."`). */
export function stripUrlQuotes(value: string): string {
  return value
    .trim()
    .replace(/^["']+|["']+$/g, "")
    .trim();
}

export function expandUrlTokens(raw: string): string[] {
  return raw
    .split(",")
    .map((token) => stripUrlQuotes(token))
    .filter(Boolean);
}

export function isHttpUrl(value: string): boolean {
  try {
    const url = new URL(stripUrlQuotes(value));
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

export function normalizeUrlKey(value: string): string {
  try {
    const url = new URL(stripUrlQuotes(value));
    const path = url.pathname === "/" ? "/" : url.pathname.replace(/\/$/, "");
    return `${url.protocol.toLowerCase()}//${url.host.toLowerCase()}${path}${url.search}`;
  } catch {
    return stripUrlQuotes(value).toLowerCase();
  }
}

export type UrlRowError = "invalid" | "duplicate";

export function validateUrlList(
  urls: string[],
): Partial<Record<number, UrlRowError>> {
  const errors: Partial<Record<number, UrlRowError>> = {};
  const seen = new Map<string, number>();
  urls.forEach((url, index) => {
    if (!isHttpUrl(url)) {
      errors[index] = "invalid";
      return;
    }
    const key = normalizeUrlKey(url);
    const prior = seen.get(key);
    if (prior !== undefined) {
      errors[index] = "duplicate";
    } else {
      seen.set(key, index);
    }
  });
  return errors;
}

export function canAddUrls(current: string[], next: string[]): string | null {
  if (current.length + next.length > MAX_URLS) {
    return `At most ${MAX_URLS} URLs are allowed.`;
  }
  return null;
}

export function canAddFiles(current: number, next: number): string | null {
  if (current + next > MAX_FILES) {
    return `At most ${MAX_FILES} files are allowed.`;
  }
  return null;
}

export function validatePdfFile(file: File): string | null {
  const extension = file.name.toLowerCase().split(".").pop() || "";
  const allowed = SOURCE_FILE_TYPES[extension];
  if (!allowed || (file.type && !allowed.includes(file.type))) {
    return SOURCE_FILE_MESSAGE;
  }
  if (file.size === 0) return "This file is empty. Choose a file with content.";
  if (file.size > MAX_SOURCE_PDF_BYTES) return "File must be 25 MB or smaller.";
  return null;
}
