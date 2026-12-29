"use client";

import { useRouter } from "next/navigation";

import { useAuth } from "@/components/AuthProvider";
import { LoginForm } from "@/components/LoginForm";
import { DEFAULT_TENANT_SLUG } from "@/lib/config";

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();

  return (
    <>
      <h1>Sign in</h1>
      <p>Your session is kept in this browser tab only and ends when the tab closes.</p>
      <LoginForm
        defaultTenant={DEFAULT_TENANT_SLUG}
        onSubmit={async (tenant, email, password) => {
          await login(tenant, email, password);
          router.replace("/");
        }}
      />
    </>
  );
}
