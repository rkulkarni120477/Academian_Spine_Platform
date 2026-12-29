"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { RequireAuth } from "@/components/RequireAuth";
import { ErrorMessage, StatusBadge, describeError } from "@/components/ui";
import { spinesApi } from "@/lib/api";
import { canCreateSpine } from "@/lib/permissions";
import type { SpineListItem } from "@/lib/types";

function SpineList() {
  const { token, tenant, me } = useAuth();
  const [spines, setSpines] = useState<SpineListItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token || !tenant) return;
    let cancelled = false;
    // One request. The list endpoint carries latest_status for each spine.
    spinesApi
      .list({ token, tenant })
      .then((list) => {
        if (!cancelled) setSpines(list);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(describeError(err));
      });
    return () => {
      cancelled = true;
    };
  }, [token, tenant]);

  return (
    <>
      <div className="button-row">
        <h1>Spines</h1>
        {canCreateSpine(me?.role) ? (
          <Link href="/spines/new" className="button-link">
            New spine
          </Link>
        ) : null}
      </div>
      <ErrorMessage message={error} />
      {spines === null && !error ? <p role="status">Loading spines...</p> : null}
      {spines && spines.length === 0 ? <p>No spines yet.</p> : null}
      {spines && spines.length > 0 ? (
        <table>
          <caption className="sr-only">Spines in this tenant</caption>
          <thead>
            <tr>
              <th scope="col">Title</th>
              <th scope="col">Latest version status</th>
            </tr>
          </thead>
          <tbody>
            {spines.map((spine) => (
              <tr key={spine.id}>
                <td>
                  <Link href={`/spines/${spine.id}`}>{spine.title}</Link>
                </td>
                <td>
                  <StatusBadge status={spine.latest_status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </>
  );
}

export default function HomePage() {
  return (
    <RequireAuth>
      <SpineList />
    </RequireAuth>
  );
}
