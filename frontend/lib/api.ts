import { API_BASE_URL, API_PREFIX } from "@/lib/config";
import type {
  AuditOut,
  DirectoryUser,
  GenerationJob,
  MeResponse,
  ReviewQueueItem,
  Role,
  RowOut,
  SourceOut,
  SpineListItem,
  SpineOut,
  TokenResponse,
  ValidationOut,
  VersionOut,
} from "@/lib/types";
import type { RowFields } from "@/lib/contract";

/** Dispatched on window when the server rejects a bearer token (401). */
export const UNAUTHORIZED_EVENT = "spine:unauthorized";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PATCH";
  body?: unknown;
  token?: string | null;
  tenant?: string | null;
}

function buildHeaders(opts: RequestOptions): Headers {
  const headers = new Headers({ Accept: "application/json" });
  if (opts.body !== undefined) {
    headers.set("Content-Type", "application/json");
  }
  if (opts.tenant) {
    headers.set("X-Tenant-Slug", opts.tenant);
  }
  if (opts.token) {
    headers.set("Authorization", `Bearer ${opts.token}`);
  }
  return headers;
}

/** Turn a FastAPI error body into a short, human-readable message. Never render raw HTML. */
export function messageFromBody(status: number, body: unknown): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") {
      return detail;
    }
    if (Array.isArray(detail)) {
      const parts = detail
        .map((item) =>
          item && typeof item === "object" && "msg" in item
            ? String((item as { msg: unknown }).msg)
            : "",
        )
        .filter(Boolean);
      if (parts.length > 0) {
        return parts.join("; ");
      }
    }
  }
  return `Request failed (HTTP ${status})`;
}

export function url(path: string): string {
  return `${API_BASE_URL}${API_PREFIX}${path}`;
}

export async function apiRequest<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const response = await fetch(url(path), {
    method: opts.method ?? "GET",
    headers: buildHeaders(opts),
    body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
    cache: "no-store",
  });

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  let parsed: unknown = undefined;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = undefined;
    }
  }

  if (!response.ok) {
    if (response.status === 401 && opts.token && typeof window !== "undefined") {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    throw new ApiError(response.status, messageFromBody(response.status, parsed));
  }
  return parsed as T;
}

/** Fetch an export file with auth headers and return the blob plus a suggested filename. */
export async function downloadExport(
  spineId: string,
  versionId: string,
  format: "csv" | "xlsx",
  session: { token: string; tenant: string },
): Promise<{ blob: Blob; filename: string }> {
  const response = await fetch(
    url(
      `/spines/${encodeURIComponent(spineId)}/versions/${encodeURIComponent(versionId)}/export/${format}`,
    ),
    {
      headers: buildHeaders({ token: session.token, tenant: session.tenant }),
      cache: "no-store",
    },
  );
  if (!response.ok) {
    if (response.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    let body: unknown = undefined;
    try {
      body = await response.json();
    } catch {
      body = undefined;
    }
    throw new ApiError(response.status, messageFromBody(response.status, body));
  }
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const match = /filename="([^"]+)"/.exec(disposition);
  const filename = match ? match[1] : `spine-${spineId}-v.${format}`;
  return { blob: await response.blob(), filename };
}

/* ----- Typed endpoint helpers ----- */

export const authApi = {
  login: (tenant: string, email: string, password: string) =>
    apiRequest<TokenResponse>("/auth/login", {
      method: "POST",
      tenant,
      body: { email, password },
    }),
  me: (token: string, tenant: string) => apiRequest<MeResponse>("/auth/me", { token, tenant }),
  logout: (token: string, tenant: string) =>
    apiRequest<void>("/auth/logout", { method: "POST", token, tenant }),
};

export interface Auth {
  token: string;
  tenant: string;
}

export const spinesApi = {
  list: (a: Auth) => apiRequest<SpineListItem[]>("/spines", a),
  get: (a: Auth, spineId: string) => apiRequest<SpineOut>(`/spines/${spineId}`, a),
  create: (a: Auth, title: string) =>
    apiRequest<SpineOut>("/spines", { method: "POST", body: { title }, ...a }),
  versions: (a: Auth, spineId: string) =>
    apiRequest<VersionOut[]>(`/spines/${spineId}/versions`, a),
  clone: (a: Auth, spineId: string, versionId: string) =>
    apiRequest<VersionOut>(`/spines/${spineId}/versions/${versionId}/clone`, {
      method: "POST",
      ...a,
    }),
  rows: (a: Auth, spineId: string, versionId: string) =>
    apiRequest<RowOut[]>(`/spines/${spineId}/versions/${versionId}/rows`, a),
  addRow: (a: Auth, spineId: string, versionId: string, fields: Partial<RowFields>) =>
    apiRequest<RowOut>(`/spines/${spineId}/versions/${versionId}/rows`, {
      method: "POST",
      body: { fields },
      ...a,
    }),
  updateRow: (
    a: Auth,
    spineId: string,
    versionId: string,
    rowId: string,
    contentRevision: number,
    fields: Partial<RowFields>,
  ) =>
    apiRequest<RowOut>(`/spines/${spineId}/versions/${versionId}/rows/${rowId}`, {
      method: "PATCH",
      body: { content_revision: contentRevision, fields },
      ...a,
    }),
  validation: (a: Auth, spineId: string, versionId: string) =>
    apiRequest<ValidationOut>(`/spines/${spineId}/versions/${versionId}/validation`, a),
  audit: (a: Auth, spineId: string, versionId: string) =>
    apiRequest<AuditOut[]>(`/spines/${spineId}/versions/${versionId}/audit`, a),
  assignSme: (a: Auth, spineId: string, versionId: string, smeUserId: string) =>
    apiRequest<VersionOut>(`/spines/${spineId}/versions/${versionId}/assign-sme`, {
      method: "POST",
      body: { sme_user_id: smeUserId },
      ...a,
    }),
  submit: (a: Auth, spineId: string, versionId: string) =>
    apiRequest<VersionOut>(`/spines/${spineId}/versions/${versionId}/submit`, {
      method: "POST",
      ...a,
    }),
  requestChanges: (a: Auth, spineId: string, versionId: string, comment: string) =>
    apiRequest<VersionOut>(`/spines/${spineId}/versions/${versionId}/request-changes`, {
      method: "POST",
      body: { comment },
      ...a,
    }),
  approve: (a: Auth, spineId: string, versionId: string) =>
    apiRequest<VersionOut>(`/spines/${spineId}/versions/${versionId}/approve`, {
      method: "POST",
      ...a,
    }),
  publish: (a: Auth, spineId: string, versionId: string) =>
    apiRequest<VersionOut>(`/spines/${spineId}/versions/${versionId}/publish`, {
      method: "POST",
      ...a,
    }),
};

export const directoryApi = {
  users: (a: Auth, opts: { role?: Role; includeInactive?: boolean } = {}) => {
    const params = new URLSearchParams();
    if (opts.role) params.set("role", opts.role);
    if (opts.includeInactive) params.set("include_inactive", "true");
    const query = params.toString();
    return apiRequest<DirectoryUser[]>(`/directory/users${query ? `?${query}` : ""}`, a);
  },
};

export const reviewsApi = {
  queue: (a: Auth) => apiRequest<ReviewQueueItem[]>("/reviews/queue", a),
};

export const generationApi = {
  request: (a: Auth, spineId: string, librarySourceId: string) =>
    apiRequest<GenerationJob>(`/spines/${encodeURIComponent(spineId)}/generation-jobs`, {
      method: "POST",
      body: { library_source_id: librarySourceId },
      ...a,
    }),
  job: (a: Auth, jobId: string) =>
    apiRequest<GenerationJob>(`/generation-jobs/${encodeURIComponent(jobId)}`, a),
};

export const libraryApi = {
  list: (a: Auth) => apiRequest<SourceOut[]>("/library", a),
  addText: (a: Auth, title: string, content: string) =>
    apiRequest<SourceOut>("/library/text", { method: "POST", body: { title, content }, ...a }),
  addUrl: (a: Auth, title: string, sourceUrl: string) =>
    apiRequest<SourceOut>("/library/url", {
      method: "POST",
      body: { title, url: sourceUrl },
      ...a,
    }),
  bind: (a: Auth, spineId: string, librarySourceId: string) =>
    apiRequest<SourceOut>(`/spines/${spineId}/sources`, {
      method: "POST",
      body: { library_source_id: librarySourceId },
      ...a,
    }),
  boundTo: (a: Auth, spineId: string) => apiRequest<SourceOut[]>(`/spines/${spineId}/sources`, a),
};
