"use client";

import { cn } from "@/lib/utils";
import { formatSpineStatus } from "@/lib/status";
import { unpackStatusLabel } from "@/lib/unpack-status";
import {
  formatRowReviewStatus,
  type RowReviewDisplay,
} from "@/lib/review-display";
import type { SpineStatus } from "@/types/api";
import {
  FileText,
  CheckCircle2,
  AlertTriangle,
  Eye,
  Globe,
  CircleDashed,
  Sparkles,
  Loader2,
} from "lucide-react";

const statusConfig: Record<
  SpineStatus,
  { className: string; icon: typeof FileText }
> = {
  DRAFT: {
    className: "bg-slate-100 text-slate-700 border-slate-200",
    icon: FileText,
  },
  GENERATING: {
    className: "bg-blue-50 text-blue-700 border-blue-200",
    icon: Loader2,
  },
  GENERATED: {
    className: "bg-cyan-50 text-cyan-700 border-cyan-200",
    icon: Sparkles,
  },
  IN_REVIEW: {
    className: "bg-amber-50 text-amber-700 border-amber-200",
    icon: Eye,
  },
  CHANGES_REQUESTED: {
    className: "bg-orange-50 text-orange-700 border-orange-200",
    icon: AlertTriangle,
  },
  APPROVED: {
    className: "bg-green-50 text-green-700 border-green-200",
    icon: CheckCircle2,
  },
  PUBLISHED: {
    className: "bg-emerald-50 text-emerald-800 border-emerald-200",
    icon: Globe,
  },
};

export function StatusBadge({
  status,
  className,
}: {
  status: SpineStatus | string;
  className?: string;
}) {
  const key = status as SpineStatus;
  const config = statusConfig[key] || {
    className: "bg-slate-100 text-slate-600 border-slate-200",
    icon: CircleDashed,
  };
  const Icon = config.icon;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium",
        config.className,
        className,
      )}
    >
      <Icon
        className={cn("h-3.5 w-3.5", key === "GENERATING" && "animate-spin")}
      />
      {formatSpineStatus(status)}
    </span>
  );
}

/**
 * K12 enhancer progress. ``running`` is the spinner. ``completed`` is shown only
 * when ``showFinished`` is set, so lists stay quiet after a run ends.
 */
export function EnrichmentBadge({
  status,
  showFinished = false,
  className,
}: {
  status: string | null | undefined;
  showFinished?: boolean;
  className?: string;
}) {
  if (status === "running") {
    return (
      <span
        data-testid="enrichment-badge"
        title="Standards and certificate objectives are being mapped onto the rows."
        className={cn(
          "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium",
          "bg-violet-50 text-violet-700 border-violet-200",
          className,
        )}
      >
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
        Enriching…
      </span>
    );
  }
  if (status === "completed" && showFinished) {
    return (
      <span
        data-testid="enrichment-badge"
        title="The enhancer finished mapping standards onto the current rows."
        className={cn(
          "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium",
          "bg-violet-50 text-violet-700 border-violet-200",
          className,
        )}
      >
        <CheckCircle2 className="h-3.5 w-3.5" />
        Enhancer finished
      </span>
    );
  }
  return null;
}

/** ChatGPT unpack progress. Open sessions count saved batches; complete stays until the next unpack. */
export function UnpackBadge({
  status,
  committedBatches,
  totalBatches,
  subject,
  className,
}: {
  status?: string | null;
  committedBatches?: number | null;
  totalBatches?: number | null;
  subject?: string | null;
  className?: string;
}) {
  const label = unpackStatusLabel({
    unpack_status: status,
    unpack_committed_batches: committedBatches,
    unpack_total_batches: totalBatches,
    unpack_subject: subject,
  });
  if (!label) return null;
  const done = status === "completed";
  return (
    <span
      data-testid="unpack-badge"
      title={subject ? `${subject}: ${label}` : "ChatGPT unpack progress"}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium",
        "bg-teal-50 text-teal-800 border-teal-200",
        className,
      )}
    >
      {done ? (
        <CheckCircle2 className="h-3.5 w-3.5" />
      ) : (
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
      )}
      {label}
    </span>
  );
}

const reviewConfig: Record<
  RowReviewDisplay,
  { className: string; icon: typeof FileText }
> = {
  NOT_REVIEWED: {
    className: "bg-slate-100 text-slate-600 border-slate-200",
    icon: CircleDashed,
  },
  PASSED: {
    className: "bg-green-50 text-green-700 border-green-200",
    icon: CheckCircle2,
  },
  NEEDS_CHANGES: {
    className: "bg-orange-50 text-orange-700 border-orange-200",
    icon: AlertTriangle,
  },
};

export function ReviewBadge({
  status,
  className,
}: {
  status: RowReviewDisplay | string | null | undefined;
  className?: string;
}) {
  const key: RowReviewDisplay =
    status === "PASSED" || status === "NEEDS_CHANGES" ? status : "NOT_REVIEWED";
  const config = reviewConfig[key];
  const Icon = config.icon;
  return (
    <span
      data-testid="review-badge"
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium",
        config.className,
        className,
      )}
    >
      <Icon className="h-3.5 w-3.5" />
      {formatRowReviewStatus(key)}
    </span>
  );
}
