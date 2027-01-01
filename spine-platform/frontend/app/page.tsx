"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect } from "react";

import { useAuth } from "@/components/AuthProvider";
import { LandingPage } from "@/components/LandingPage";
import { TenantSignIn } from "@/components/TenantSignIn";

/**
 * "/" is the landing page for anonymous visitors: tenant cards, or the sign-in for the tenant
 * named in ?tenant=<slug>. Signed-in users go to the spine list. Client-side logic keeps the
 * static export shell intact (a server redirect would emit an error shell).
 */
function HomeInner() {
  const { status } = useAuth();
  const router = useRouter();
  const tenant = useSearchParams().get("tenant");

  useEffect(() => {
    if (status === "authenticated") {
      router.replace("/spines/");
    } else if (status === "choosing") {
      router.replace("/login/");
    }
  }, [status, router]);

  if (status === "authenticated" || status === "choosing") return null;
  return tenant ? <TenantSignIn slug={tenant} /> : <LandingPage />;
}

export default function HomePage() {
  return (
    <Suspense fallback={null}>
      <HomeInner />
    </Suspense>
  );
}
