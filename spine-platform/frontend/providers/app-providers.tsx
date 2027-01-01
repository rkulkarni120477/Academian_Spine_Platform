"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { StaticExportRouteFallback } from "@/components/static-export-fallback";
import { IdentityProvider } from "@/providers/identity-provider";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";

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
          <StaticExportRouteFallback>{children}</StaticExportRouteFallback>
          <Toaster richColors closeButton position="top-right" />
        </TooltipProvider>
      </IdentityProvider>
    </QueryClientProvider>
  );
}
