import type { ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const state = vi.hoisted(() => ({ roles: [] as string[] }));

vi.mock("@/providers/identity-provider", () => ({
  useIdentity: () => ({ roles: state.roles, isLoading: false, role: null }),
}));
vi.mock("@/components/app-shell", () => ({
  AppShell: ({ children }: { children: ReactNode }) => <>{children}</>,
}));
vi.mock("@/components/page-header", () => ({
  PageHeader: ({ title }: { title: string }) => <h1>{title}</h1>,
}));
vi.mock("@/lib/api-client", () => ({
  api: {
    get: () => Promise.resolve({ items: [] }),
    post: () => Promise.resolve({}),
    put: () => Promise.resolve({}),
  },
  ApiError: class extends Error {},
}));

import AdministrationPage from "@/app/admin/page";

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <AdministrationPage />
    </QueryClientProvider>,
  );
}

afterEach(() => {
  cleanup();
  state.roles = [];
});

describe("administration page", () => {
  it("opens for a Super Administrator, who can grant the Tenant Administrator role", async () => {
    state.roles = ["SUPER_ADMIN"];
    renderPage();
    expect(
      screen.getByRole("heading", { name: "Administration" }),
    ).toBeTruthy();
    expect(await screen.findByLabelText("Tenant Administrator")).toBeTruthy();
  });

  it("opens for a Tenant Administrator without the Tenant Administrator grant option", async () => {
    state.roles = ["ADMIN"];
    renderPage();
    expect(screen.getByLabelText("Creator")).toBeTruthy();
    expect(screen.queryByLabelText("Tenant Administrator")).toBeNull();
  });

  it("refuses everyone else", () => {
    state.roles = ["CREATOR", "VIEWER"];
    renderPage();
    expect(screen.getByRole("alert").textContent).toContain(
      "requires the Tenant Administrator",
    );
    expect(screen.queryByLabelText("Add member")).toBeNull();
  });
});
