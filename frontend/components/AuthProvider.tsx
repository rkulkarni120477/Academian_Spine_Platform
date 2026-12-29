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
import type { MeResponse } from "@/lib/types";

type AuthStatus = "loading" | "anonymous" | "authenticated";

interface AuthContextValue {
  status: AuthStatus;
  me: MeResponse | null;
  token: string | null;
  tenant: string | null;
  /** Logs in and loads the identity. Throws ApiError on failure. */
  login: (tenant: string, email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  // Decide the initial status from storage so no effect needs a synchronous setState.
  const [status, setStatus] = useState<AuthStatus>(() =>
    typeof window !== "undefined" && readSession() === null ? "anonymous" : "loading",
  );
  const [me, setMe] = useState<MeResponse | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [tenant, setTenant] = useState<string | null>(null);

  const expire = useCallback(() => {
    clearSession();
    setToken(null);
    setTenant(null);
    setMe(null);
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

  const login = useCallback(async (tenantSlug: string, email: string, password: string) => {
    const slug = tenantSlug.trim().toLowerCase();
    const issued = await authApi.login(slug, email, password);
    const identity = await authApi.me(issued.access_token, slug);
    writeSession({ token: issued.access_token, tenant: slug, expiresAt: issued.expires_at });
    setToken(issued.access_token);
    setTenant(slug);
    setMe(identity);
    setStatus("authenticated");
  }, []);

  const logout = useCallback(async () => {
    if (token && tenant) {
      try {
        await authApi.logout(token, tenant);
      } catch {
        // The local session is cleared regardless; the server session expires on its own.
      }
    }
    expire();
  }, [token, tenant, expire]);

  const value = useMemo<AuthContextValue>(
    () => ({ status, me, token, tenant, login, logout }),
    [status, me, token, tenant, login, logout],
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
