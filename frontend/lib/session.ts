/**
 * Session storage for the bearer token. PRD NFR-SEC-08: the token lives in sessionStorage
 * only, never localStorage or cookies readable by script. It is cleared when the tab closes.
 */
const TOKEN_KEY = "spine.session.token";
const TENANT_KEY = "spine.session.tenant";
const EXPIRES_KEY = "spine.session.expiresAt";

export interface StoredSession {
  token: string;
  tenant: string;
  expiresAt: string;
}

function store(): Storage | null {
  if (typeof window === "undefined") {
    return null;
  }
  return window.sessionStorage;
}

export function readSession(): StoredSession | null {
  const s = store();
  if (!s) {
    return null;
  }
  const token = s.getItem(TOKEN_KEY);
  const tenant = s.getItem(TENANT_KEY);
  const expiresAt = s.getItem(EXPIRES_KEY);
  if (!token || !tenant || !expiresAt) {
    return null;
  }
  if (Date.parse(expiresAt) <= Date.now()) {
    clearSession();
    return null;
  }
  return { token, tenant, expiresAt };
}

export function writeSession(session: StoredSession): void {
  const s = store();
  if (!s) {
    return;
  }
  s.setItem(TOKEN_KEY, session.token);
  s.setItem(TENANT_KEY, session.tenant);
  s.setItem(EXPIRES_KEY, session.expiresAt);
}

export function clearSession(): void {
  const s = store();
  if (!s) {
    return;
  }
  s.removeItem(TOKEN_KEY);
  s.removeItem(TENANT_KEY);
  s.removeItem(EXPIRES_KEY);
}
