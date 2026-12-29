"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { RequireAuth } from "@/components/RequireAuth";
import { ErrorMessage, StatusBadge, describeError } from "@/components/ui";
import { spinesApi } from "@/lib/api";
import type { SpineOut, VersionOut } from "@/lib/types";

interface QueueItem {
  spine: SpineOut;
  version: VersionOut;
}

function ReviewQueue() {
  const { token, tenant, me } = useAuth();
  const [items, setItems] = useState<QueueItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token || !tenant) return;
    let cancelled = false;
    (async () => {
      try {
        const auth = { token, tenant };
        const spines = await spinesApi.list(auth);
        const perSpine = await Promise.all(
          spines.map(async (spine) => {
            const versions = await spinesApi.versions(auth, spine.id);
            return versions
              .filter((v) => v.status === "IN_REVIEW" || v.status === "APPROVED")
              .map((version) => ({ spine, version }));
          }),
        );
        if (!cancelled) setItems(perSpine.flat());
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
      <h1>Review queue</h1>
      <p>
        Versions currently in review or approved. Approval and publication are human decisions made
        by the buttons on each version&apos;s page. The AI never approves or publishes.
      </p>
      <p className="muted">
        Note: the backend has no dedicated queue endpoint yet, so this list is built from the spines
        and their versions. Your role ({me?.role}) controls which actions appear on each version.
      </p>
      <ErrorMessage message={error} />
      {items === null && !error ? <p role="status">Loading queue...</p> : null}
      {items && items.length === 0 ? <p>Nothing is waiting for review.</p> : null}
      {items && items.length > 0 ? (
        <table>
          <caption className="sr-only">Versions in review or approved</caption>
          <thead>
            <tr>
              <th scope="col">Spine</th>
              <th scope="col">Version</th>
              <th scope="col">Status</th>
              <th scope="col">Open</th>
            </tr>
          </thead>
          <tbody>
            {items.map(({ spine, version }) => (
              <tr key={version.id}>
                <td>{spine.title}</td>
                <td>v{version.version_number}</td>
                <td>
                  <StatusBadge status={version.status} />
                </td>
                <td>
                  <Link href={`/reviews/${spine.id}/${version.id}`}>
                    Review
                    <span className="sr-only">
                      {" "}
                      {spine.title} v{version.version_number}
                    </span>
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </>
  );
}

export default function ReviewsPage() {
  return (
    <RequireAuth>
      <ReviewQueue />
    </RequireAuth>
  );
}
