import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, UNAUTHORIZED_EVENT, apiRequest, messageFromBody } from "@/lib/api";

afterEach(() => {
  vi.unstubAllGlobals();
});

function stubFetch(response: Response) {
  const fn = vi.fn().mockResolvedValue(response);
  vi.stubGlobal("fetch", fn);
  return fn;
}

describe("apiRequest", () => {
  it("sends the tenant header and bearer token on authenticated calls", async () => {
    const fetchMock = stubFetch(
      new Response(JSON.stringify({ id: "1", title: "T", created_by: "u" }), { status: 200 }),
    );

    await apiRequest("/spines/1", { token: "tok", tenant: "acme" });

    const [, init] = fetchMock.mock.calls[0];
    const headers = new Headers(init.headers);
    expect(headers.get("X-Tenant-Slug")).toBe("acme");
    expect(headers.get("Authorization")).toBe("Bearer tok");
    expect(String(fetchMock.mock.calls[0][0])).toContain("/api/v1/spines/1");
  });

  it("sends a JSON body with a content type when a body is given", async () => {
    const fetchMock = stubFetch(new Response(JSON.stringify({}), { status: 201 }));

    await apiRequest("/spines", { method: "POST", body: { title: "X" }, token: "t", tenant: "a" });

    const [, init] = fetchMock.mock.calls[0];
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({ title: "X" });
    expect(new Headers(init.headers).get("Content-Type")).toBe("application/json");
  });

  it("returns undefined for 204 responses", async () => {
    stubFetch(new Response(null, { status: 204 }));
    await expect(apiRequest("/auth/logout", { method: "POST" })).resolves.toBeUndefined();
  });

  it("throws ApiError with the server detail message", async () => {
    stubFetch(new Response(JSON.stringify({ detail: "forbidden" }), { status: 403 }));
    await expect(apiRequest("/spines", { token: "t", tenant: "a" })).rejects.toMatchObject({
      name: "ApiError",
      status: 403,
      message: "forbidden",
    });
  });

  it("announces an expired token so the session can be cleared", async () => {
    stubFetch(new Response(JSON.stringify({ detail: "not authenticated" }), { status: 401 }));
    const listener = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, listener);
    try {
      await expect(apiRequest("/spines", { token: "t", tenant: "a" })).rejects.toBeInstanceOf(
        ApiError,
      );
      expect(listener).toHaveBeenCalledTimes(1);
    } finally {
      window.removeEventListener(UNAUTHORIZED_EVENT, listener);
    }
  });
});

describe("messageFromBody", () => {
  it("joins FastAPI validation messages", () => {
    const body = { detail: [{ msg: "field required" }, { msg: "too long" }] };
    expect(messageFromBody(422, body)).toBe("field required; too long");
  });

  it("falls back to a status message for unknown bodies", () => {
    expect(messageFromBody(500, "<html>oops</html>")).toBe("Request failed (HTTP 500)");
  });
});
