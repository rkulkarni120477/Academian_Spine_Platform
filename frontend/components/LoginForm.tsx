"use client";

import { useState, type FormEvent } from "react";

import { ErrorMessage, describeError } from "@/components/ui";

export interface LoginFormProps {
  defaultTenant: string;
  onSubmit: (tenant: string, email: string, password: string) => Promise<void>;
}

export function LoginForm({ defaultTenant, onSubmit }: LoginFormProps) {
  const [tenant, setTenant] = useState(defaultTenant);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await onSubmit(tenant, email, password);
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(false);
      setPassword("");
    }
  }

  return (
    <form onSubmit={handleSubmit} aria-describedby={error ? "login-error" : undefined}>
      <div className="field">
        <label htmlFor="tenant">Tenant slug</label>
        <input
          id="tenant"
          name="tenant"
          type="text"
          autoComplete="organization"
          required
          value={tenant}
          onChange={(e) => setTenant(e.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor="email">Email</label>
        <input
          id="email"
          name="email"
          type="email"
          autoComplete="username"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor="password">Password</label>
        <input
          id="password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
          maxLength={72}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </div>
      <div id="login-error">
        <ErrorMessage message={error} />
      </div>
      <button type="submit" disabled={busy}>
        {busy ? "Signing in..." : "Sign in"}
      </button>
    </form>
  );
}
