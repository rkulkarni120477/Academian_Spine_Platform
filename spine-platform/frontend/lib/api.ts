import { API_BASE_URL, API_PREFIX } from "@/lib/config";
import type {
  LocalLoginResponse,
  MeResponse,
  TenantDirectoryResponse,
} from "@/lib/types";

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
  method?: "GET" | "POST";
  body?: unknown;
  token?: string | null;
  /** Tenant id (UUID). Sent as X-Tenant-Id on authenticated calls. */
  tenant?: string | null;
}

function buildHeaders(opts: RequestOptions): Headers {
  const headers = new Headers({ Accept: "application/json" });
  if (opts.body !== undefined) {
    headers.set("Content-Type", "application/json");
  }
  if (opts.tenant) {
    headers.set("X-Tenant-Id", opts.tenant);
  }
  if (opts.token) {
    headers.set("Authorization", `Bearer ${opts.token}`);
  }
  return headers;
}

/** Turn a FastAPI or envelope error body into a short, human-readable message. Never HTML. */
export function messageFromBody(status: number, body: unknown): string {
  if (body && typeof body === "object") {
    const envelope = (body as { error?: unknown }).error;
    if (envelope && typeof envelope === "object" && "message" in envelope) {
      const message = (envelope as { message: unknown }).message;
      if (typeof message === "string" && message) {
        return message;
      }
    }
    if ("detail" in body) {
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
  }
  return `Request failed (HTTP ${status})`;
}

export function url(path: string): string {
  return `${API_BASE_URL}${API_PREFIX}${path}`;
}

export async function apiRequest<T>(
  path: string,
  opts: RequestOptions = {},
): Promise<T> {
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
    if (
      response.status === 401 &&
      opts.token &&
      typeof window !== "undefined"
    ) {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    throw new ApiError(
      response.status,
      messageFromBody(response.status, parsed),
    );
  }
  return parsed as T;
}

/* ----- Typed endpoint helpers. Only routes that exist in the target API. ----- */

export const authApi = {
  /** Local password login (SPINE_ENV=local only). Returns a token and the user's tenants. */
  /** Local mode only. With a tenant slug the token carries only that tenant. */
  login: (email: string, password: string, tenant?: string) =>
    apiRequest<LocalLoginResponse>("/auth/local/login", {
      method: "POST",
      body: tenant ? { email, password, tenant } : { email, password },
    }),
  /** Local mode only: active tenants (slug and name) for the landing page. */
  tenants: () => apiRequest<TenantDirectoryResponse>("/auth/local/tenants"),
  me: (token: string, tenant: string) =>
    apiRequest<MeResponse>("/me", { token, tenant }),
  logout: (token: string, tenant: string) =>
    apiRequest<void>("/auth/logout", { method: "POST", token, tenant }),
};
