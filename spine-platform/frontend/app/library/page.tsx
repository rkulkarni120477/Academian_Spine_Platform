"use client";

import { RequireAuth } from "@/components/RequireAuth";
import { NotYetAvailable } from "@/components/ui";

export default function LibraryPage() {
  return (
    <RequireAuth>
      <h1>Library</h1>
      <NotYetAvailable
        feature="Source library"
        reason="The library API is not ported to the target yet (Phase E, route port)."
      />
    </RequireAuth>
  );
}
