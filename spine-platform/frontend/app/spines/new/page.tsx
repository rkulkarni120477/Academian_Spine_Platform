"use client";

import { RequireAuth } from "@/components/RequireAuth";
import { NotYetAvailable } from "@/components/not-yet-available";

export default function NewSpinePage() {
  return (
    <RequireAuth>
      <h1>New spine</h1>
      <NotYetAvailable
        feature="Create spine"
        reason="Spine creation is not ported to the target yet (Phase E, route port)."
      />
    </RequireAuth>
  );
}
