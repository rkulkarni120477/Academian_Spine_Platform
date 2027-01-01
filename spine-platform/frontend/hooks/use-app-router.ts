"use client";

import { useMemo } from "react";
import { useRouter } from "next/navigation";
import { isRecoveredPath, navigateToRecoveredPath } from "@/lib/app-navigation";

export function useAppRouter() {
  const router = useRouter();
  return useMemo(() => {
    const push: typeof router.push = (...args) => {
      if (isRecoveredPath(args[0])) navigateToRecoveredPath(args[0], "push");
      else router.push(...args);
    };
    const replace: typeof router.replace = (...args) => {
      if (isRecoveredPath(args[0])) navigateToRecoveredPath(args[0], "replace");
      else router.replace(...args);
    };
    return { ...router, push, replace };
  }, [router]);
}
