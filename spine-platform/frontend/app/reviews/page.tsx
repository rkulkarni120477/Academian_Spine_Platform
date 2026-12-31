"use client";

import { RequireAuth } from "@/components/RequireAuth";
import { NotYetAvailable } from "@/components/ui";

export default function ReviewsPage() {
  return (
    <RequireAuth>
      <h1>Reviews</h1>
      <NotYetAvailable
        feature="Review queue"
        reason="The review API is not ported to the target yet (Phase E, route port)."
      />
    </RequireAuth>
  );
}
