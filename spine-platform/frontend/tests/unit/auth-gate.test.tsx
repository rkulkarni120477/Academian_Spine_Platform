import type { ReactNode } from "react";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const state = vi.hoisted(() => ({
  isLoading: false,
  isAuthenticated: false,
  pathname: "/spines/",
  replace: vi.fn(),
}));

vi.mock("@/providers/identity-provider", () => ({
  IdentityProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
  useIdentity: () => ({
    isLoading: state.isLoading,
    isAuthenticated: state.isAuthenticated,
  }),
}));
vi.mock("next/navigation", () => ({
  usePathname: () => state.pathname,
  useRouter: () => ({ replace: state.replace }),
}));
vi.mock("@/components/static-export-fallback", () => ({
  StaticExportRouteFallback: ({ children }: { children: ReactNode }) => (
    <>{children}</>
  ),
}));

import { AppProviders } from "@/providers/app-providers";

afterEach(() => {
  cleanup();
  state.replace.mockReset();
  state.isLoading = false;
  state.isAuthenticated = false;
  state.pathname = "/spines/";
});

describe("page gate (session restore and login redirect)", () => {
  it("renders no page content while the session is loading, so no data request fires early", () => {
    state.isLoading = true;
    render(
      <AppProviders>
        <p>protected page</p>
      </AppProviders>,
    );
    expect(screen.queryByText("protected page")).toBeNull();
    expect(state.replace).not.toHaveBeenCalled();
  });

  it("sends an anonymous visitor to the landing page and renders no protected content", () => {
    render(
      <AppProviders>
        <p>protected page</p>
      </AppProviders>,
    );
    expect(screen.queryByText("protected page")).toBeNull();
    expect(state.replace).toHaveBeenCalledWith("/");
  });

  it("renders protected content for an authenticated user", () => {
    state.isAuthenticated = true;
    render(
      <AppProviders>
        <p>protected page</p>
      </AppProviders>,
    );
    expect(screen.getByText("protected page")).toBeTruthy();
    expect(state.replace).not.toHaveBeenCalled();
  });

  it("always renders the login page, even when anonymous", () => {
    state.pathname = "/login/";
    render(
      <AppProviders>
        <p>login form</p>
      </AppProviders>,
    );
    expect(screen.getByText("login form")).toBeTruthy();
    expect(state.replace).not.toHaveBeenCalled();
  });
});
