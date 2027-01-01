"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { StaticExportRouteFallback } from "@/components/static-export-fallback";
import { IdentityProvider, useIdentity } from "@/providers/identity-provider";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";

/**
 * Pages mount only after the stored session is restored. Their data hooks fire while
 * they mount, so rendering earlier sent unauthenticated requests (401). Anonymous visitors
 * go to the landing page; the landing page and the login page are always rendered.
 */
function AuthGate({ children }: { children: ReactNode }) {
  const { isLoading, isAuthenticated } = useIdentity();
  const pathname = usePathname();
  const router = useRouter();
  const onPublic = pathname.startsWith("/login") || pathname === "/";

  useEffect(() => {
    if (!onPublic && !isLoading && !isAuthenticated) {
      router.replace("/");
    }
  }, [onPublic, isLoading, isAuthenticated, router]);

  if (onPublic) return <>{children}</>;
  if (!isAuthenticated) return null;
  return <>{children}</>;
}

export function AppProviders({ children }: { children: ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 15_000,
            refetchOnWindowFocus: false,
            retry: 1,
          },
        },
      }),
  );

  return (
    <QueryClientProvider client={client}>
      <IdentityProvider>
        <TooltipProvider>
          <AuthGate>
            <StaticExportRouteFallback>{children}</StaticExportRouteFallback>
          </AuthGate>
          <Toaster richColors closeButton position="top-right" />
        </TooltipProvider>
      </IdentityProvider>
    </QueryClientProvider>
  );
}
