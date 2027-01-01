"use client";

/**
 * Identity adapter. The reference app read a dev header (X-Dev-User-Id) and a dev user
 * picker. The target replaces both with the Cognito-shaped login in components/AuthProvider
 * (bearer token and tenant header). This module keeps the reference `useIdentity()` surface
 * so ported pages do not change, and it reads everything from the target auth context.
 */
import {
  createContext,
  useContext,
  useLayoutEffect,
  useMemo,
  useRef,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/components/AuthProvider";
import { setIdentityProvider } from "@/lib/api-client";
import { queryKeys } from "@/lib/query-keys";
import type { MeResponse, UserRole } from "@/types/api";

type IdentityContextValue = {
  userId: string | null;
  me: MeResponse | null;
  role: UserRole | null;
  /** All roles held in the current tenant. A super administrator holds SUPER_ADMIN. */
  roles: string[];
  isLoading: boolean;
  isAuthenticated: boolean;
  /** Always false in the target: there is no dev user picker. */
  devPickerEnabled: false;
  /** No-op in the target. Identity comes from the login, not a picker. */
  setUserId: (id: string | null) => void;
  logout: () => Promise<void>;
  refreshMe: () => Promise<void>;
};

const IdentityContext = createContext<IdentityContextValue | null>(null);

export function IdentityProvider({ children }: { children: ReactNode }) {
  const auth = useAuth();
  const queryClient = useQueryClient();
  const authRef = useRef({ token: auth.token, tenant: auth.tenant });

  useLayoutEffect(() => {
    authRef.current = { token: auth.token, tenant: auth.tenant };
  }, [auth.token, auth.tenant]);

  // Layout effect: child queries start in passive effects, so the bearer token must be
  // in place before they run. A passive effect here sent the first request unauthenticated.
  useLayoutEffect(() => {
    setIdentityProvider({
      getIdentityHeader: (): Record<string, string> => {
        const { token, tenant } = authRef.current;
        if (!token || !tenant) return {};
        return { Authorization: `Bearer ${token}`, "X-Tenant-Id": tenant };
      },
    });
  }, []);

  const value = useMemo<IdentityContextValue>(
    () => ({
      userId: auth.me?.user_id ?? null,
      me: (auth.me as MeResponse | null) ?? null,
      role: (auth.me?.role as UserRole | undefined) ?? null,
      roles: auth.me?.roles ?? (auth.me?.role ? [auth.me.role] : []),
      isLoading: auth.status === "loading",
      isAuthenticated: auth.status === "authenticated",
      devPickerEnabled: false,
      setUserId: () => {},
      logout: auth.logout,
      refreshMe: async () => {
        await queryClient.invalidateQueries({ queryKey: queryKeys.me });
      },
    }),
    [auth.me, auth.status, auth.logout, queryClient],
  );

  return (
    <IdentityContext.Provider value={value}>
      {children}
    </IdentityContext.Provider>
  );
}

export function useIdentity(): IdentityContextValue {
  const ctx = useContext(IdentityContext);
  if (!ctx) throw new Error("useIdentity must be used within IdentityProvider");
  return ctx;
}

export function roleDisplayLabel(
  role: UserRole | string | null | undefined,
): string {
  if (role === "SUPER_ADMIN") return "Super Administrator";
  if (role === "ADMIN") return "Tenant Administrator";
  if (role === "SME_REVIEWER") return "SME Reviewer";
  if (role === "CREATOR") return "Creator";
  if (role === "VIEWER") return "Viewer";
  return role || "";
}
