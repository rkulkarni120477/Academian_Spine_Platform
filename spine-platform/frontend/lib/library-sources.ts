import type { LibraryCrawlStatus, LibrarySourceRecord } from "@/types/api";

export const LIBRARY_STATES: { key: string; code: string; name: string }[] = [
  { key: "california", code: "CA", name: "California" },
  { key: "colorado", code: "CO", name: "Colorado" },
  { key: "florida", code: "FL", name: "Florida" },
  { key: "indiana", code: "IN", name: "Indiana" },
  { key: "ohio", code: "OH", name: "Ohio" },
  { key: "texas", code: "TX", name: "Texas" },
];

export function libraryStatusLabel(status: string, active = true): string {
  const words = status
    .toLowerCase()
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
  return active ? words : `Inactive · ${words}`;
}

export function libraryOptionLabel(source: LibrarySourceRecord): string {
  const count = source.item_count ?? 0;
  const where = source.state_code || source.original_filename || "";
  const status = libraryStatusLabel(source.crawl_status, source.is_active);
  return [
    source.name,
    where,
    status,
    source.usable ? `${count} items` : "no usable extract",
  ]
    .filter(Boolean)
    .join(" · ");
}

/** True when the source was saved for this Create Spine cluster and pathway. */
export function matchesLibraryPathway(
  source: LibrarySourceRecord,
  cluster: string,
  pathway: string,
): boolean {
  if (!cluster.trim() || !pathway.trim()) return false;
  return (
    String(source.metadata?.cluster || "") === cluster &&
    String(source.metadata?.pathway || "") === pathway
  );
}

export function crawlStatusVariant(
  status: LibraryCrawlStatus | string,
  active: boolean,
): "default" | "secondary" | "destructive" | "outline" {
  if (!active) return "outline";
  if (status === "COMPLETED" || status === "FAILED") return "outline";
  if (status === "PARTIALLY_COMPLETED") return "secondary";
  return "outline";
}

export function crawlStatusClassName(
  status: LibraryCrawlStatus | string,
  active: boolean,
): string | undefined {
  if (!active) return undefined;
  if (status === "COMPLETED") return "border-blue-200 bg-blue-50 text-blue-700";
  if (status === "FAILED") return "border-red-200 bg-red-50 text-red-700";
  return undefined;
}
