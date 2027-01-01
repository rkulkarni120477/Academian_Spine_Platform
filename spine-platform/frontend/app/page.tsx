"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

/**
 * The spine list is the home page. The reference dashboard needs a metrics route the target
 * does not have yet. A client redirect keeps the static export shell intact (a server
 * redirect would emit an error shell without the app's root document).
 */
export default function HomePage() {
  const router = useRouter();
  useEffect(() => {
    router.replace("/spines/");
  }, [router]);
  return null;
}
