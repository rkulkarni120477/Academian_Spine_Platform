"use client";

import { Suspense } from "react";
import SpinesPageInner from "./spines-inner";
import { AppShell } from "@/components/app-shell";
import { PageSkeleton } from "@/components/page-skeletons";

export default function SpinesPage() {
  return (
    <Suspense
      fallback={
        <AppShell>
          <PageSkeleton />
        </AppShell>
      }
    >
      <SpinesPageInner />
    </Suspense>
  );
}
