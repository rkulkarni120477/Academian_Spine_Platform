import type { ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const state = vi.hoisted(() => ({
  directory: vi.fn(),
  login: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  authApi: { tenants: () => state.directory() },
}));
vi.mock("@/components/AuthProvider", () => ({
  useAuth: () => ({ login: state.login, status: "anonymous" }),
}));

import { LandingPage } from "@/components/LandingPage";
import { TenantSignIn } from "@/components/TenantSignIn";

const TENANTS = [
  { slug: "academian-2", name: "Academian" },
  { slug: "academian", name: "Academian Local" },
];

function renderWithQuery(ui: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>{ui}</QueryClientProvider>,
  );
}

afterEach(() => {
  cleanup();
  state.directory.mockReset();
  state.login.mockReset();
});

describe("landing page", () => {
  it("shows one card per active tenant, each linking to ?tenant=<slug>", async () => {
    state.directory.mockResolvedValue({ tenants: TENANTS });
    renderWithQuery(<LandingPage />);

    await screen.findByRole("link", { name: /Academian Local/ });
    const tenantLinks = screen
      .getAllByRole("link")
      .filter((link) => link.getAttribute("href")?.startsWith("/?tenant="));
    expect(tenantLinks.map((link) => link.getAttribute("href"))).toEqual([
      "/?tenant=academian-2",
      "/?tenant=academian",
    ]);
    expect(
      screen.getByRole("link", { name: /Sign in without choosing a tenant/ }),
    ).toBeTruthy();
  });

  it("says so when no tenant is available", async () => {
    state.directory.mockResolvedValue({ tenants: [] });
    renderWithQuery(<LandingPage />);
    expect(
      await screen.findByText("No tenants are available yet."),
    ).toBeTruthy();
  });

  it("shows the error when the directory cannot be loaded", async () => {
    state.directory.mockRejectedValue(new Error("down"));
    renderWithQuery(<LandingPage />);
    expect((await screen.findByRole("alert")).textContent).toContain("down");
  });
});

describe("tenant sign-in", () => {
  it("passes the tenant slug from the URL to the login call", async () => {
    state.directory.mockResolvedValue({ tenants: TENANTS });
    state.login.mockResolvedValue(undefined);
    const { container } = renderWithQuery(<TenantSignIn slug="academian-2" />);

    expect(
      await screen.findByRole("heading", { name: "Sign in" }),
    ).toBeTruthy();
    fireEvent.change(container.querySelector("#email") as HTMLInputElement, {
      target: { value: "creator@local.invalid" },
    });
    fireEvent.change(container.querySelector("#password") as HTMLInputElement, {
      target: { value: "pw" },
    });
    fireEvent.submit(container.querySelector("form") as HTMLFormElement);

    expect(state.login).toHaveBeenCalledWith(
      "creator@local.invalid",
      "pw",
      "academian-2",
    );
  });

  it("shows 'Tenant not found' and no form for an unknown slug", async () => {
    state.directory.mockResolvedValue({ tenants: TENANTS });
    const { container } = renderWithQuery(<TenantSignIn slug="nonexistent" />);

    expect(
      await screen.findByRole("heading", { name: "Tenant not found" }),
    ).toBeTruthy();
    expect(container.querySelector("form")).toBeNull();
  });
});
