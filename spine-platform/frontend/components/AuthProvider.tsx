"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { authApi, UNAUTHORIZED_EVENT } from "@/lib/api";
import { clearSession, readSession, writeSession } from "@/lib/session";
import type { LocalTenant, MeResponse } from "@/lib/types";

/**
 * loading: restoring a stored session. anonymous: signed out.
 * choosing: password accepted; the user picks a tenant (token held in memory only).
 * authenticated: a tenant is selected and the session is stored in sessionStorage.
 */
type AuthStatus = "loading" | "anonymous" | "choosing" | "authenticated";

interface PendingLogin {
  token: string;
  tenants: LocalTenant[];
  expiresAt: string;
}

interface AuthContextValue {
  status: AuthStatus;
  me: MeResponse | null;
  token: string | null;
  /** Selected tenant id (UUID). */
  tenant: string | null;
  tenantName: string | null;
  /** Tenants offered after a password login; non-empty only while status is "choosing". */
  pendingTenants: LocalTenant[];
  /** Checks the password. Throws ApiError on failure. */
  login: (email: string, password: string, tenant?: string) => Promise<void>;
  /** Selects a tenant from the pending login and loads the identity. */
  chooseTenant: (tenantId: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  // Decide the initial status from storage so no effect needs a synchronous setState.
  const [status, setStatus] = useState<AuthStatus>(() =>
    typeof window !== "undefined" && readSession() === null
      ? "anonymous"
      : "loading",
  );
  const [me, setMe] = useState<MeResponse | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [tenant, setTenant] = useState<string | null>(null);
  const [tenantName, setTenantName] = useState<string | null>(null);
  const [pending, setPending] = useState<PendingLogin | null>(null);

  const expire = useCallback(() => {
    clearSession();
    setToken(null);
    setTenant(null);
    setTenantName(null);
    setMe(null);
    setPending(null);
    setStatus("anonymous");
  }, []);

  // Restore a session from sessionStorage on first load.
  useEffect(() => {
    const stored = readSession();
    if (!stored) {
      return;
    }
    let cancelled = false;
    authApi
      .me(stored.token, stored.tenant)
      .then((identity) => {
        if (cancelled) return;
        setToken(stored.token);
        setTenant(stored.tenant);
        setTenantName(stored.tenantName);
        setMe(identity);
        setStatus("authenticated");
      })
      .catch(() => {
        if (!cancelled) expire();
      });
    return () => {
      cancelled = true;
    };
  }, [expire]);

  // Any 401 from an authenticated call ends the session.
  useEffect(() => {
    window.addEventListener(UNAUTHORIZED_EVENT, expire);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, expire);
  }, [expire]);

  const chooseTenant = useCallback(
    async (tenantId: string) => {
      if (!pending) {
        throw new Error("Sign in again to choose a tenant.");
      }
      const chosen = pending.tenants.find((item) => item.id === tenantId);
      if (!chosen) {
        throw new Error("That tenant is not available for this account.");
      }
      const identity = await authApi.me(pending.token, chosen.id);
      writeSession({
        token: pending.token,
        tenant: chosen.id,
        tenantName: chosen.name,
        expiresAt: pending.expiresAt,
      });
      setToken(pending.token);
      setTenant(chosen.id);
      setTenantName(chosen.name);
      setMe(identity);
      setPending(null);
      setStatus("authenticated");
    },
    [pending],
  );

  const login = useCallback(
    async (email: string, password: string, tenant?: string) => {
      const issued = await authApi.login(
        email.trim().toLowerCase(),
        password,
        tenant,
      );
      if (issued.tenants.length === 0) {
        throw new Error(
          "This account has no active tenant. Ask an administrator.",
        );
      }
      const next: PendingLogin = {
        token: issued.access_token,
        tenants: issued.tenants,
        expiresAt: new Date(
          Date.now() + issued.expires_in * 1000,
        ).toISOString(),
      };
      setPending(next);
      if (issued.tenants.length === 1) {
        // Single tenant: no choice to make. Select it directly.
        const only = issued.tenants[0];
        const identity = await authApi.me(next.token, only.id);
        writeSession({
          token: next.token,
          tenant: only.id,
          tenantName: only.name,
          expiresAt: next.expiresAt,
        });
        setToken(next.token);
        setTenant(only.id);
        setTenantName(only.name);
        setMe(identity);
        setPending(null);
        setStatus("authenticated");
        return;
      }
      setStatus("choosing");
    },
    [],
  );

  const logout = useCallback(async () => {
    if (token && tenant) {
      try {
        await authApi.logout(token, tenant);
      } catch {
        // The local session is cleared regardless; the server token expires on its own.
      }
    }
    expire();
  }, [token, tenant, expire]);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      me,
      token,
      tenant,
      tenantName,
      pendingTenants: pending ? pending.tenants : [],
      login,
      chooseTenant,
      logout,
    }),
    [
      status,
      me,
      token,
      tenant,
      tenantName,
      pending,
      login,
      chooseTenant,
      logout,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
