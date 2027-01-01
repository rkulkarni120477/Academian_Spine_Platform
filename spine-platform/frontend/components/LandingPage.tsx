"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { ErrorMessage, describeError } from "@/components/not-yet-available";
import { authApi } from "@/lib/api";

/** Tenant cards for anonymous visitors. Each card opens that tenant's sign-in at /?tenant=<slug>. */
export function LandingPage() {
  const directory = useQuery({
    queryKey: ["tenant-directory"],
    queryFn: () => authApi.tenants(),
  });

  return (
    <section className="login-card max-w-3xl" aria-labelledby="landing-title">
      <p className="login-eyebrow">Academian Spine Platform</p>
      <h1 id="landing-title">Choose your tenant</h1>
      <p className="login-note">Select a tenant to sign in to its workspace.</p>

      {directory.isPending && <p role="status">Loading tenants...</p>}
      {directory.isError && (
        <ErrorMessage message={describeError(directory.error)} />
      )}
      {directory.data && directory.data.tenants.length === 0 && (
        <p className="login-note">No tenants are available yet.</p>
      )}

      {directory.data && directory.data.tenants.length > 0 && (
        <ul className="mt-4 grid gap-4 sm:grid-cols-2" aria-label="Tenants">
          {directory.data.tenants.map((tenant) => (
            <li key={tenant.slug}>
              <Link
                href={{ pathname: "/", query: { tenant: tenant.slug } }}
                className="block rounded-lg border border-slate-200 bg-white p-5 shadow-sm transition hover:border-slate-400 hover:shadow-md focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
              >
                <span className="block text-base font-semibold text-slate-900">
                  {tenant.name}
                </span>
                <span className="mt-1 block text-sm text-slate-500">
                  {tenant.slug}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}

      <p className="login-note mt-6">
        <Link href="/login/" className="underline">
          Sign in without choosing a tenant
        </Link>
      </p>
    </section>
  );
}
