import type { ApiErrorBody } from "@/types/api";
import { UNAUTHORIZED_EVENT } from "@/lib/api";
import { API_BASE_URL } from "@/lib/config";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details?: unknown;
  readonly requestId?: string;

  constructor(opts: {
    status: number;
    code: string;
    message: string;
    details?: unknown;
    requestId?: string;
  }) {
    super(opts.message);
    this.name = "ApiError";
    this.status = opts.status;
    this.code = opts.code;
    this.details = opts.details;
    this.requestId = opts.requestId;
  }
}

export function parseApiError(
  status: number,
  body: unknown,
  requestId?: string | null,
): ApiError {
  const envelope = body as ApiErrorBody | null;
  if (envelope && typeof envelope === "object" && envelope.error) {
    return new ApiError({
      status,
      code: envelope.error.code || "UNKNOWN_ERROR",
      message: envelope.error.message || "Request failed",
      details: envelope.error.details,
      requestId: requestId || undefined,
    });
  }
  return new ApiError({
    status,
    code: status === 401 ? "AUTH_REQUIRED" : "UNKNOWN_ERROR",
    message: typeof body === "string" && body ? body : `HTTP ${status}`,
    requestId: requestId || undefined,
  });
}

export type IdentityProvider = {
  getIdentityHeader: () => Record<string, string>;
};

const DEFAULT_BASE = API_BASE_URL;

let identityProvider: IdentityProvider = {
  getIdentityHeader: () => ({}),
};

export function setIdentityProvider(provider: IdentityProvider): void {
  identityProvider = provider;
}

export function getIdentityHeaders(): Record<string, string> {
  return identityProvider.getIdentityHeader();
}

export function getApiBaseUrl(): string {
  if (typeof window !== "undefined") {
    return process.env.NEXT_PUBLIC_API_BASE_URL || DEFAULT_BASE;
  }
  return (
    process.env.BACKEND_URL ||
    process.env.NEXT_PUBLIC_API_BASE_URL ||
    DEFAULT_BASE
  );
}

type RequestOptions = {
  method?: string;
  body?: unknown;
  query?: Record<string, string | number | boolean | null | undefined>;
  signal?: AbortSignal;
};

export function buildApiUrl(
  path: string,
  query?: RequestOptions["query"],
): string {
  const base = getApiBaseUrl();
  const isAbsolutePath =
    path.startsWith("http://") || path.startsWith("https://");
  const url = new URL(isAbsolutePath ? path : `${base}${path}`, "http://local");

  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value === undefined || value === null || value === "") continue;
      url.searchParams.set(key, String(value));
    }
  }

  if (isAbsolutePath) {
    return url.toString();
  }

  // For an absolute API base, preserve the backend origin.
  if (base.startsWith("http://") || base.startsWith("https://")) {
    return url.toString();
  }

  // Local development with a relative API base.
  return `${url.pathname}${url.search}`;
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...identityProvider.getIdentityHeader(),
  };
  let body: string | FormData | undefined;
  if (options.body !== undefined) {
    if (typeof FormData !== "undefined" && options.body instanceof FormData) {
      body = options.body;
      // Let the browser set multipart boundary; do not set Content-Type.
    } else {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(options.body);
    }
  }

  const res = await fetch(buildApiUrl(path, options.query), {
    method: options.method || "GET",
    headers,
    body,
    signal: options.signal,
  });

  const requestId =
    res.headers.get("X-Request-ID") || res.headers.get("x-request-id");
  const text = await res.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = text;
    }
  }

  if (!res.ok) {
    // A rejected bearer token ends the session. The auth provider listens for this event.
    if (
      res.status === 401 &&
      headers.Authorization &&
      typeof window !== "undefined"
    ) {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    throw parseApiError(res.status, parsed, requestId);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return parsed as T;
}

export const api = {
  get: <T>(
    path: string,
    query?: RequestOptions["query"],
    signal?: AbortSignal,
  ) => apiRequest<T>(path, { method: "GET", query, signal }),
  post: <T>(path: string, body?: unknown, query?: RequestOptions["query"]) =>
    apiRequest<T>(path, { method: "POST", body, query }),
  patch: <T>(path: string, body?: unknown) =>
    apiRequest<T>(path, { method: "PATCH", body }),
  put: <T>(path: string, body?: unknown) =>
    apiRequest<T>(path, { method: "PUT", body }),
  delete: <T>(path: string, body?: unknown) =>
    apiRequest<T>(path, { method: "DELETE", body }),
  upload: <T>(
    path: string,
    formData: FormData,
    query?: RequestOptions["query"],
  ) => apiRequest<T>(path, { method: "POST", body: formData, query }),
};
