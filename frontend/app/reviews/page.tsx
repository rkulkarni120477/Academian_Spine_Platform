"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { RequireAuth } from "@/components/RequireAuth";
import { ErrorMessage, StatusBadge, describeError } from "@/components/ui";
import { reviewsApi } from "@/lib/api";
import { canViewReviewQueue } from "@/lib/permissions";
import type { ReviewQueueItem } from "@/lib/types";

function ReviewQueue() {
  const { token, tenant, me } = useAuth();
  const allowed = canViewReviewQueue(me?.role);
  const [items, setItems] = useState<ReviewQueueItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token || !tenant || !allowed) return;
    let cancelled = false;
    reviewsApi
      .queue({ token, tenant })
      .then((queue) => {
        if (!cancelled) setItems(queue);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(describeError(err));
      });
    return () => {
      cancelled = true;
    };
  }, [token, tenant, allowed]);

  return (
    <>
      <h1>Review queue</h1>
      <p>
        Versions waiting for SME review or changes. SME reviewers see versions assigned to them;
        admins see all of them. Approval and publication are human decisions made on each
        version&apos;s page. The AI never approves or publishes.
      </p>
      {!allowed ? (
        <p>The review queue is available to SME reviewers and admins.</p>
      ) : (
        <>
          <ErrorMessage message={error} />
          {items === null && !error ? <p role="status">Loading queue...</p> : null}
          {items && items.length === 0 ? <p>Nothing is waiting for review.</p> : null}
          {items && items.length > 0 ? (
            <table>
              <caption className="sr-only">Versions waiting for review</caption>
              <thead>
                <tr>
                  <th scope="col">Spine</th>
                  <th scope="col">Version</th>
                  <th scope="col">Status</th>
                  <th scope="col">Open</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.version_id}>
                    <td>{item.spine_title}</td>
                    <td>v{item.version_number}</td>
                    <td>
                      <StatusBadge status={item.status} />
                    </td>
                    <td>
                      <Link href={`/reviews/${item.spine_id}/${item.version_id}`}>
                        Review
                        <span className="sr-only">
                          {" "}
                          {item.spine_title} v{item.version_number}
                        </span>
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </>
      )}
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
