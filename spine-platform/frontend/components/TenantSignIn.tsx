"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { useAuth } from "@/components/AuthProvider";
import { LoginForm } from "@/components/LoginForm";
import { ErrorMessage, describeError } from "@/components/not-yet-available";
import { authApi } from "@/lib/api";

/**
 * Sign-in for one tenant, opened from /?tenant=<slug>. The token issued here carries only
 * that tenant. An unknown or inactive slug gets a "not found" view and no form.
 */
export function TenantSignIn({ slug }: { slug: string }) {
  const { login } = useAuth();
  const directory = useQuery({
    queryKey: ["tenant-directory"],
    queryFn: () => authApi.tenants(),
  });

  if (directory.isPending) {
    return <p role="status">Loading...</p>;
  }
  if (directory.isError) {
    return <ErrorMessage message={describeError(directory.error)} />;
  }

  const tenant = directory.data.tenants.find((item) => item.slug === slug);
  if (!tenant) {
    return (
      <section className="login-card" aria-labelledby="login-title">
        <p className="login-eyebrow">Academian Spine Platform</p>
        <h1 id="login-title">Tenant not found</h1>
        <p className="login-note">
          No active tenant matches this link.{" "}
          <Link href="/" className="underline">
            Choose a tenant
          </Link>
          .
        </p>
      </section>
    );
  }

  return (
    <section className="login-card" aria-labelledby="login-title">
      <p className="login-eyebrow">{tenant.name}</p>
      <h1 id="login-title">Sign in</h1>
      <p className="login-note">
        Your session is kept in this browser tab only and ends when the tab
        closes.
      </p>
      <LoginForm
        onSubmit={async (email, password) => {
          await login(email, password, tenant.slug);
        }}
      />
      <p className="login-note mt-4">
        <Link href="/" className="underline">
          Choose a different tenant
        </Link>
      </p>
    </section>
  );
}
