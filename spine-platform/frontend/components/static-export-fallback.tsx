"use client";

import type { ReactNode } from "react";

/**
 * Slice 1 has no dynamic detail routes, so the reference static-export fallback is not
 * needed. Children render directly. Revisit when detail routes are ported.
 */
export function StaticExportRouteFallback({
  children,
}: {
  children: ReactNode;
}) {
  return <>{children}</>;
}
