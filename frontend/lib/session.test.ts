import { afterEach, describe, expect, it } from "vitest";

import { clearSession, readSession, writeSession } from "@/lib/session";

const future = new Date(Date.now() + 60_000).toISOString();

afterEach(() => {
  window.sessionStorage.clear();
  window.localStorage.clear();
});

describe("session storage", () => {
  it("keeps the token in sessionStorage and never in localStorage", () => {
    writeSession({ token: "secret-token", tenant: "acme", expiresAt: future });

    expect(window.sessionStorage.length).toBeGreaterThan(0);
    expect(window.localStorage.length).toBe(0);
    expect(readSession()).toEqual({ token: "secret-token", tenant: "acme", expiresAt: future });
  });

  it("returns null and clears storage once the token has expired", () => {
    const past = new Date(Date.now() - 1000).toISOString();
    writeSession({ token: "old", tenant: "acme", expiresAt: past });

    expect(readSession()).toBeNull();
    expect(window.sessionStorage.getItem("spine.session.token")).toBeNull();
  });

  it("clearSession removes everything", () => {
    writeSession({ token: "t", tenant: "acme", expiresAt: future });
    clearSession();
    expect(readSession()).toBeNull();
  });
});
