import { afterEach, describe, expect, it, vi } from "vitest";

import { directoryApi, generationApi, reviewsApi } from "@/lib/api";
import { canRequestGeneration, canViewReviewQueue } from "@/lib/permissions";

afterEach(() => {
  vi.unstubAllGlobals();
});

function stubFetch() {
  const fn = vi.fn().mockResolvedValue(new Response("[]", { status: 200 }));
  vi.stubGlobal("fetch", fn);
  return fn;
}

describe("directory and review API helpers", () => {
  it("passes role and include_inactive as query parameters", async () => {
    const fetchMock = stubFetch();
    await directoryApi.users({ token: "t", tenant: "a" }, { role: "SME_REVIEWER" });
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/directory\/users\?role=SME_REVIEWER$/);
  });

  it("omits the query string when no options are given", async () => {
    const fetchMock = stubFetch();
    await directoryApi.users({ token: "t", tenant: "a" });
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/directory\/users$/);
  });

  it("calls the review queue endpoint", async () => {
    const fetchMock = stubFetch();
    await reviewsApi.queue({ token: "t", tenant: "a" });
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/reviews\/queue$/);
  });

  it("posts a generation request with only the library source id", async () => {
    const fetchMock = stubFetch();
    await generationApi.request({ token: "t", tenant: "a" }, "spine-1", "src-1");
    const [target, init] = fetchMock.mock.calls[0];
    expect(String(target)).toMatch(/\/spines\/spine-1\/generation-jobs$/);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({ library_source_id: "src-1" });
  });
});

describe("queue and generation visibility", () => {
  it("shows the review queue only to SME reviewers and admins", () => {
    expect(canViewReviewQueue("SME_REVIEWER")).toBe(true);
    expect(canViewReviewQueue("ADMIN")).toBe(true);
    expect(canViewReviewQueue("CREATOR")).toBe(false);
    expect(canViewReviewQueue("VIEWER")).toBe(false);
  });

  it("lets only writers request generation", () => {
    expect(canRequestGeneration("CREATOR")).toBe(true);
    expect(canRequestGeneration("SME_REVIEWER")).toBe(false);
  });
});
