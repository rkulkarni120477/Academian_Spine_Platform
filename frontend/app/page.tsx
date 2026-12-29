"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { RequireAuth } from "@/components/RequireAuth";
import { ErrorMessage, StatusBadge, describeError } from "@/components/ui";
import { spinesApi } from "@/lib/api";
import { canCreateSpine } from "@/lib/permissions";
import type { SpineOut, VersionStatus } from "@/lib/types";

interface SpineSummary extends SpineOut {
  latestStatus: VersionStatus | null;
}

function SpineList() {
  const { token, tenant, me } = useAuth();
  const [spines, setSpines] = useState<SpineSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token || !tenant) return;
    let cancelled = false;
    (async () => {
      try {
        const auth = { token, tenant };
        const list = await spinesApi.list(auth);
        // The list endpoint does not carry status, so take the newest version per spine.
        const summaries = await Promise.all(
          list.map(async (spine) => {
            const versions = await spinesApi.versions(auth, spine.id);
            const newest = versions.reduce<null | (typeof versions)[number]>(
              (best, v) => (best === null || v.version_number > best.version_number ? v : best),
              null,
            );
            return { ...spine, latestStatus: newest ? newest.status : null };
          }),
        );
        if (!cancelled) setSpines(summaries);
      } catch (err) {
        if (!cancelled) setError(describeError(err));
      }
    })();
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
                  <StatusBadge status={spine.latestStatus} />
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
