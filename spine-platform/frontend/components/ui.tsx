import type { VersionStatus } from "@/lib/types";

const STATUS_LABELS: Record<VersionStatus, string> = {
  DRAFT: "Draft",
  GENERATING: "Generating",
  GENERATED: "Generated",
  IN_REVIEW: "In review",
  CHANGES_REQUESTED: "Changes requested",
  APPROVED: "Approved",
  PUBLISHED: "Published",
};

/** Status badge. Text carries the meaning; colour is only a hint. */
export function StatusBadge({ status }: { status: VersionStatus | null }) {
  if (status === null) {
    return <span className="badge badge-none">No versions</span>;
  }
  return (
    <span className={`badge badge-${status.toLowerCase()}`}>
      {STATUS_LABELS[status]}
    </span>
  );
}

/** Inline error. Text only; never HTML. */
export function ErrorMessage({ message }: { message: string | null }) {
  if (!message) {
    return null;
  }
  return (
    <p role="alert" className="error">
      {message}
    </p>
  );
}

/** Honest placeholder for a backend capability that does not exist yet. */
export function NotYetAvailable({
  feature,
  reason,
}: {
  feature: string;
  reason: string;
}) {
  return (
    <section className="not-available" aria-label={feature}>
      <h3>{feature}</h3>
      <p>Not yet available. {reason}</p>
    </section>
  );
}

export function describeError(err: unknown): string {
  if (err instanceof Error) {
    return err.message;
  }
  return "Something went wrong.";
}
