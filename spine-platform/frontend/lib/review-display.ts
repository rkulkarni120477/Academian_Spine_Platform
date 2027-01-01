import type { ReviewComment } from "@/types/api";

export type RowReviewApiStatus = "PASSED" | "NEEDS_CHANGES";
export type RowReviewDisplay = RowReviewApiStatus | "NOT_REVIEWED";

export interface DerivedRowReview {
  status: RowReviewDisplay;
  comment_text: string;
}

export function formatRowReviewStatus(
  status: string | null | undefined,
): string {
  if (status === "PASSED") return "Passed";
  if (status === "NEEDS_CHANGES") return "Needs Changes";
  return "Not Reviewed";
}

export function isRowReviewApiStatus(
  value: string | null | undefined,
): value is RowReviewApiStatus {
  return value === "PASSED" || value === "NEEDS_CHANGES";
}

export function deriveRowReviews(
  comments: ReviewComment[] | undefined,
): Record<string, DerivedRowReview> {
  const derived: Record<string, DerivedRowReview> = {};
  const ordered = [...(comments || [])].sort((a, b) =>
    a.created_at.localeCompare(b.created_at),
  );
  for (const comment of ordered) {
    if (!comment.spine_row_id) continue;
    derived[comment.spine_row_id] = {
      status: isRowReviewApiStatus(comment.review_status)
        ? comment.review_status
        : "NOT_REVIEWED",
      comment_text: comment.comment_text,
    };
  }
  return derived;
}

export function countRowReviews(
  rowIds: string[],
  derived: Record<string, DerivedRowReview>,
): { passed: number; needsChanges: number; notReviewed: number } {
  let passed = 0;
  let needsChanges = 0;
  let notReviewed = 0;
  for (const id of rowIds) {
    const status = derived[id]?.status;
    if (status === "PASSED") passed += 1;
    else if (status === "NEEDS_CHANGES") needsChanges += 1;
    else notReviewed += 1;
  }
  return { passed, needsChanges, notReviewed };
}

/** Overall request-changes notes are stored without a row id. */
export function isRequestChangesSummary(comment: ReviewComment): boolean {
  return !comment.spine_row_id && comment.review_status === "NEEDS_CHANGES";
}

export interface FeedbackRound {
  index: number;
  closedAt: string | null;
  summary: ReviewComment | null;
  items: ReviewComment[];
}

export function splitFeedbackRounds(comments: ReviewComment[] | undefined): {
  current: FeedbackRound | null;
  older: FeedbackRound[];
} {
  const ordered = [...(comments || [])].sort((a, b) =>
    (a.created_at || "").localeCompare(b.created_at || ""),
  );
  const rounds: ReviewComment[][] = [];
  let bucket: ReviewComment[] = [];
  for (const comment of ordered) {
    bucket.push(comment);
    if (isRequestChangesSummary(comment)) {
      rounds.push(bucket);
      bucket = [];
    }
  }
  if (bucket.length) rounds.push(bucket);

  const mapped: FeedbackRound[] = rounds.map((items, index) => {
    const summary = [...items].reverse().find(isRequestChangesSummary) || null;
    return {
      index: index + 1,
      closedAt:
        summary?.created_at || items[items.length - 1]?.created_at || null,
      summary,
      items,
    };
  });
  if (!mapped.length) return { current: null, older: [] };
  return {
    current: mapped[mapped.length - 1],
    older: mapped.slice(0, -1).reverse(),
  };
}

export function commentFeedbackRoundIndex(
  comments: ReviewComment[] | undefined,
  commentId: string,
): number | null {
  const { current, older } = splitFeedbackRounds(comments);
  const rounds = [...[...older].reverse(), ...(current ? [current] : [])];
  return (
    rounds.find((round) => round.items.some((item) => item.id === commentId))
      ?.index ?? null
  );
}

export function formatReviewTimestamp(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString();
}
