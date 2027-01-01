"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { useAuth } from "@/components/AuthProvider";
import { LoginForm } from "@/components/LoginForm";
import { ErrorMessage, describeError } from "@/components/not-yet-available";

function TenantChooser() {
  const { pendingTenants, chooseTenant } = useAuth();
  const router = useRouter();
  const [selected, setSelected] = useState(pendingTenants[0]?.id ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await chooseTenant(selected);
      router.replace("/");
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={handleSubmit}>
      <fieldset>
        <legend>Choose a tenant</legend>
        {pendingTenants.map((item) => (
          <div className="field" key={item.id}>
            <input
              type="radio"
              id={`tenant-${item.id}`}
              name="tenant"
              value={item.id}
              checked={selected === item.id}
              onChange={() => setSelected(item.id)}
            />
            <label htmlFor={`tenant-${item.id}`}>
              {item.name} ({item.role})
            </label>
          </div>
        ))}
      </fieldset>
      <ErrorMessage message={error} />
      <button type="submit" disabled={busy || !selected}>
        {busy ? "Opening..." : "Continue"}
      </button>
    </form>
  );
}

export default function LoginPage() {
  const { status, login } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (status === "authenticated") {
      router.replace("/");
    }
  }, [status, router]);

  return (
    <section className="login-card" aria-labelledby="login-title">
      <p className="login-eyebrow">Academian Spine Platform</p>
      <h1 id="login-title">Sign in</h1>
      <p className="login-note">
        Your session is kept in this browser tab only and ends when the tab
        closes.
      </p>
      {status === "choosing" ? (
        <TenantChooser />
      ) : (
        <LoginForm
          onSubmit={async (email, password) => {
            await login(email, password);
            // With a single tenant login completes; with several the chooser appears.
          }}
        />
      )}
    </section>
  );
}
