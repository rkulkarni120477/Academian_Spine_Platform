export const UNPACK_POLL_MS = 4_000;

export type UnpackProgress = {
  unpack_status?: string | null;
  unpack_committed_batches?: number | null;
  unpack_total_batches?: number | null;
  unpack_subject?: string | null;
};

export type SeenUnpack = {
  committed: number;
  status: string;
};

/** Column and toast copy: "2/5 unpacked" while open, "unpack complete" when finished. */
export function unpackStatusLabel(
  progress: UnpackProgress | null | undefined,
): string | null {
  if (!progress?.unpack_status || !progress.unpack_total_batches) return null;
  if (progress.unpack_status === "completed") return "unpack complete";
  if (progress.unpack_status !== "open") return null;
  const committed = progress.unpack_committed_batches ?? 0;
  return `${committed}/${progress.unpack_total_batches} unpacked`;
}

export function unpackToastDescription(
  progress: UnpackProgress,
  label: string,
): string {
  return progress.unpack_subject
    ? `${progress.unpack_subject}: ${label}`
    : label;
}

/** Toast after a saved batch or completion. A newly opened session at 0/N does not toast. */
export function unpackChangeShouldToast(
  previous: SeenUnpack,
  progress: UnpackProgress,
): boolean {
  const committed = progress.unpack_committed_batches ?? 0;
  const increased = committed > previous.committed;
  const completed =
    progress.unpack_status === "completed" && previous.status !== "completed";
  return increased || completed;
}
