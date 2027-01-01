"use client";

import { AppLink } from "@/components/app-link";
import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { useAssignedReviews, useSpine } from "@/hooks/use-api";
import { useIdentity } from "@/providers/identity-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ListSkeleton } from "@/components/page-skeletons";
import { StatusBadge } from "@/components/status-badge";
import type { ReviewDetail } from "@/types/api";

function QueueReviewCard({ review }: { review: ReviewDetail }) {
  const spine = useSpine(review.spine_id);
  // Never fall back to the spine UUID — show a neutral label until the name loads.
  const spineName = spine.data?.name || "Untitled spine";

  return (
    <Card data-testid={`review-card-${review.id}`}>
      <CardContent className="py-4 flex items-center justify-between gap-4">
        <div className="space-y-1 min-w-0">
          {spine.isLoading ? (
            <Skeleton className="h-5 w-48 max-w-full" />
          ) : (
            <p
              className="font-medium text-sm truncate"
              data-testid={`review-spine-name-${review.id}`}
            >
              {spineName}
            </p>
          )}
          <p className="text-xs text-muted-foreground font-mono truncate">
            Review {review.id}
          </p>
          <div className="flex flex-wrap gap-2 items-center">
            <span className="text-xs text-muted-foreground">
              Review: {review.status}
            </span>
            <StatusBadge status={review.version_status} />
            {review.review_due_date && (
              <span
                className="text-xs text-muted-foreground"
                data-testid={`review-due-date-${review.id}`}
              >
                Due {review.review_due_date}
              </span>
            )}
          </div>
        </div>
        <Button asChild data-testid={`open-review-${review.id}`}>
          <AppLink href={`/reviews/${review.id}/`}>Open</AppLink>
        </Button>
      </CardContent>
    </Card>
  );
}

export default function ReviewsQueuePage() {
  const { role } = useIdentity();
  const isSmeReviewer = role === "SME_REVIEWER";
  const reviews = useAssignedReviews(isSmeReviewer);
  const items = reviews.data?.items || [];

  return (
    <AppShell>
      <PageHeader
        title="SME Review Queue"
        subtitle="Assigned active reviews"
        breadcrumbs={[{ label: "SME Reviews", href: "/reviews" }]}
      />
      <div className="p-6 space-y-4" data-testid="reviews-queue">
        {!isSmeReviewer ? (
          <p
            className="text-sm text-muted-foreground"
            data-testid="reviews-queue-not-sme"
          >
            This queue is intended for SME reviewers. Backend enforces access.
          </p>
        ) : reviews.isLoading ? (
          <ListSkeleton data-testid="reviews-queue-loading" />
        ) : reviews.isError ? (
          <p
            className="text-destructive text-sm"
            role="alert"
            data-testid="reviews-queue-error"
          >
            Unable to load assigned reviews (role may not be SME_REVIEWER).
          </p>
        ) : items.length === 0 ? (
          <div
            className="rounded-lg border border-dashed p-8 text-center text-muted-foreground"
            data-testid="reviews-queue-empty"
          >
            No assigned active reviews.
          </div>
        ) : (
          <div className="space-y-2">
            {items.map((review) => (
              <QueueReviewCard key={review.id} review={review} />
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
