import { beforeEach, describe, expect, it } from "vitest";
import { clearSession, readSession, writeSession } from "@/lib/session";

const TENANT_A = "11111111-1111-4111-8111-111111111111";
const TENANT_B = "22222222-2222-4222-8222-222222222222";
const FUTURE = new Date(Date.now() + 60 * 60 * 1000).toISOString();

describe("session storage (tenant switching)", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
  });

  it("stores the selected tenant and its name", () => {
    writeSession({
      token: "t",
      tenant: TENANT_A,
      tenantName: "Tenant A",
      expiresAt: FUTURE,
    });
    expect(readSession()).toMatchObject({
      tenant: TENANT_A,
      tenantName: "Tenant A",
    });
  });

  it("replaces the tenant when the user switches", () => {
    writeSession({
      token: "t",
      tenant: TENANT_A,
      tenantName: "Tenant A",
      expiresAt: FUTURE,
    });
    writeSession({
      token: "t",
      tenant: TENANT_B,
      tenantName: "Tenant B",
      expiresAt: FUTURE,
    });
    expect(readSession()).toMatchObject({
      tenant: TENANT_B,
      tenantName: "Tenant B",
    });
  });

  it("never persists the session in localStorage", () => {
    writeSession({
      token: "secret-token",
      tenant: TENANT_A,
      tenantName: "A",
      expiresAt: FUTURE,
    });
    expect(window.localStorage.length).toBe(0);
  });

  it("returns nothing for an expired session and clears it", () => {
    const past = new Date(Date.now() - 1000).toISOString();
    writeSession({
      token: "t",
      tenant: TENANT_A,
      tenantName: "A",
      expiresAt: past,
    });
    expect(readSession()).toBeNull();
    expect(window.sessionStorage.getItem("spine.session.token")).toBeNull();
  });

  it("clearSession removes every stored field", () => {
    writeSession({
      token: "t",
      tenant: TENANT_A,
      tenantName: "A",
      expiresAt: FUTURE,
    });
    clearSession();
    expect(readSession()).toBeNull();
  });
});
