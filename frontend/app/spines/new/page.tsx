"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { useAuth } from "@/components/AuthProvider";
import { RequireAuth } from "@/components/RequireAuth";
import { ErrorMessage, describeError } from "@/components/ui";
import { spinesApi } from "@/lib/api";
import { canCreateSpine } from "@/lib/permissions";

function NewSpineForm() {
  const { token, tenant, me } = useAuth();
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!canCreateSpine(me?.role)) {
    return <p>Your role cannot create spines. Ask a Creator or Admin.</p>;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || !tenant) return;
    setError(null);
    setBusy(true);
    try {
      const spine = await spinesApi.create({ token, tenant }, title.trim());
      router.push(`/spines/${spine.id}`);
    } catch (err) {
      setError(describeError(err));
      setBusy(false);
    }
  }

  return (
    <>
      <h1>New spine</h1>
      <form onSubmit={handleSubmit}>
        <div className="field">
          <label htmlFor="spine-title">Title</label>
          <input
            id="spine-title"
            type="text"
            required
            maxLength={255}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        </div>
        <ErrorMessage message={error} />
        <button type="submit" disabled={busy || title.trim() === ""}>
          {busy ? "Creating..." : "Create spine"}
        </button>
      </form>
    </>
  );
}

export default function NewSpinePage() {
  return (
    <RequireAuth>
      <NewSpineForm />
    </RequireAuth>
  );
}
