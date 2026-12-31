"use client";

import { RequireAuth } from "@/components/RequireAuth";
import { NotYetAvailable } from "@/components/ui";

export default function HomePage() {
  return (
    <RequireAuth>
      <h1>Spines</h1>
      <NotYetAvailable
        feature="Spine list"
        reason="The spines API is not ported to the target yet (Phase E, route port)."
      />
    </RequireAuth>
  );
}
