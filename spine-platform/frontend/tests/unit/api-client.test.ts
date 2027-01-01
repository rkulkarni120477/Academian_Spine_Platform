import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, setIdentityProvider } from "@/lib/api-client";
import { UNAUTHORIZED_EVENT } from "@/lib/api";

const TENANT_A = "11111111-1111-4111-8111-111111111111";
const TENANT_B = "22222222-2222-4222-8222-222222222222";

function lastRequestHeaders(fetchMock: ReturnType<typeof vi.fn>): Headers {
  const init = fetchMock.mock.calls[
    fetchMock.mock.calls.length - 1
  ][1] as RequestInit;
  return new Headers(init.headers as HeadersInit);
}

describe("API client identity headers", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn(async () => new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    setIdentityProvider({ getIdentityHeader: () => ({}) });
  });

  it("sends the bearer token and tenant header when a session is set", async () => {
    setIdentityProvider({
      getIdentityHeader: () => ({
        Authorization: "Bearer tok-a",
        "X-Tenant-Id": TENANT_A,
      }),
    });
    await api.get("/api/v1/spines");
    const headers = lastRequestHeaders(fetchMock);
    expect(headers.get("Authorization")).toBe("Bearer tok-a");
    expect(headers.get("X-Tenant-Id")).toBe(TENANT_A);
  });

  it("sends no identity headers when signed out", async () => {
    await api.get("/api/v1/spines");
    const headers = lastRequestHeaders(fetchMock);
    expect(headers.get("Authorization")).toBeNull();
    expect(headers.get("X-Tenant-Id")).toBeNull();
  });

  it("switches the tenant header on the next request after a tenant switch", async () => {
    setIdentityProvider({
      getIdentityHeader: () => ({
        Authorization: "Bearer tok",
        "X-Tenant-Id": TENANT_A,
      }),
    });
    await api.get("/api/v1/library");
    expect(lastRequestHeaders(fetchMock).get("X-Tenant-Id")).toBe(TENANT_A);

    setIdentityProvider({
      getIdentityHeader: () => ({
        Authorization: "Bearer tok",
        "X-Tenant-Id": TENANT_B,
      }),
    });
    await api.get("/api/v1/library");
    expect(lastRequestHeaders(fetchMock).get("X-Tenant-Id")).toBe(TENANT_B);
  });

  it("fires the unauthorized event when a bearer token is rejected", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: { code: "AUTH_REQUIRED", message: "expired" },
        }),
        {
          status: 401,
        },
      ),
    );
    setIdentityProvider({
      getIdentityHeader: () => ({
        Authorization: "Bearer stale",
        "X-Tenant-Id": TENANT_A,
      }),
    });
    const listener = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, listener);
    await expect(api.get("/api/v1/spines")).rejects.toMatchObject({
      status: 401,
    });
    window.removeEventListener(UNAUTHORIZED_EVENT, listener);
    expect(listener).toHaveBeenCalledTimes(1);
  });
});
