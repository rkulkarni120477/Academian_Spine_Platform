"use client";

import { AppLink } from "@/components/app-link";
import { useEffect, useMemo, useRef, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import {
  EnrichmentBadge,
  StatusBadge,
  UnpackBadge,
} from "@/components/status-badge";
import { useSpines } from "@/hooks/use-api";
import { formatSpineStatus, spineStatusesForRole } from "@/lib/status";
import { UNPACK_POLL_MS } from "@/lib/unpack-status";
import { CLUSTER_TAXONOMY } from "@/lib/taxonomy";
import { displayUserName } from "@/lib/user-display";
import { useIdentity } from "@/providers/identity-provider";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Card, CardContent } from "@/components/ui/card";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { TableSkeleton } from "@/components/page-skeletons";
import { SpineStatus } from "@/types/api";
import { Eye, MoreHorizontal, Pencil, Plus, Search } from "lucide-react";
import { useSearchParams } from "next/navigation";

const PAGE_SIZE = 20;

export const SPINE_SEARCH_DEBOUNCE_MS = 300;

const ALL_PATHWAYS = Array.from(
  new Set(CLUSTER_TAXONOMY.flatMap((c) => c.pathways)),
).sort();

function formatUpdated(iso: string): string {
  return iso.slice(0, 10) || iso;
}

export default function SpinesPageInner() {
  const { role, userId } = useIdentity();
  const canCreate = role === "CREATOR" || role === "ADMIN";
  const isAdmin = role === "ADMIN";
  const isSmeReviewer = role === "SME_REVIEWER";
  const statusFilters: Array<SpineStatus | "ALL"> = [
    "ALL",
    ...spineStatusesForRole(role),
  ];
  const searchParams = useSearchParams();
  const initialStatus =
    (searchParams.get("status") as SpineStatus | null) || "ALL";
  const [searchInput, setSearchInput] = useState("");
  const [debouncedInput, setDebouncedInput] = useState("");
  const [status, setStatus] = useState<string>(initialStatus);
  const [cluster, setCluster] = useState<string>("ALL");
  const [pathway, setPathway] = useState<string>("ALL");
  const [offset, setOffset] = useState(0);
  const lastAppliedTrimmed = useRef("");
  const lastUrlStatus = useRef(initialStatus);

  useEffect(() => {
    const nextStatus =
      (searchParams.get("status") as SpineStatus | null) || "ALL";
    if (isSmeReviewer && nextStatus === "DRAFT") {
      lastUrlStatus.current = "ALL";
      // eslint-disable-next-line react-hooks/set-state-in-effect -- mirror the URL status filter into local state
      setStatus("ALL");
      setOffset(0);
      return;
    }
    if (nextStatus === lastUrlStatus.current) return;
    lastUrlStatus.current = nextStatus;
    setStatus(nextStatus);
    setOffset(0);
  }, [searchParams, isSmeReviewer]);

  const pathwayOptions = useMemo(
    () =>
      cluster === "ALL"
        ? ALL_PATHWAYS
        : (CLUSTER_TAXONOMY.find((c) => c.cluster === cluster)?.pathways ?? []),
    [cluster],
  );

  function handleClusterChange(next: string) {
    setOffset(0);
    setCluster(next);
    // Previously selected pathway may not belong to the new cluster.
    setPathway("ALL");
  }

  function handlePathwayChange(next: string) {
    setOffset(0);
    setPathway(next);
  }

  useEffect(() => {
    const timer = window.setTimeout(() => {
      const nextTrimmed = searchInput.trim();
      if (lastAppliedTrimmed.current === nextTrimmed) {
        return;
      }
      lastAppliedTrimmed.current = nextTrimmed;
      setDebouncedInput(searchInput);
      setOffset(0);
    }, SPINE_SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  const filters = useMemo(
    () => ({
      limit: PAGE_SIZE,
      offset,
      q: debouncedInput.trim() || undefined,
      status:
        status === "ALL" || (isSmeReviewer && status === "DRAFT")
          ? undefined
          : status,
      cluster: cluster === "ALL" ? undefined : cluster,
      pathway: pathway === "ALL" ? undefined : pathway,
    }),
    [offset, debouncedInput, status, cluster, pathway, isSmeReviewer],
  );

  const { data, isLoading, error, isFetching } = useSpines(filters, {
    refetchInterval: UNPACK_POLL_MS,
  });
  const total = data?.total || 0;
  const items = data?.items || [];
  const hasMultiplePages = total > PAGE_SIZE;

  function clearFilters() {
    setSearchInput("");
    setDebouncedInput("");
    lastAppliedTrimmed.current = "";
    setStatus("ALL");
    setCluster("ALL");
    setPathway("ALL");
    setOffset(0);
  }

  return (
    <AppShell>
      <PageHeader
        title="Spines"
        subtitle="Search and filter all career spines."
        breadcrumbs={[{ label: "Spines" }]}
        actions={
          canCreate && (
            <div className="flex flex-wrap items-center gap-2">
              <Button asChild className="gap-2" data-testid="spines-create">
                <AppLink href="/spines/new">
                  <Plus className="h-4 w-4" /> Create Spine
                </AppLink>
              </Button>
            </div>
          )
        }
      />

      {/* <div className="p-6 space-y-4"> */}
      <div className="space-y-4 p-4 sm:p-6">
        <Card>
          <CardContent className="p-4">
            <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center">
              <div className="relative w-full sm:min-w-[220px] sm:flex-1">
                <Search className="absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                <Input
                  placeholder="Search by name..."
                  value={searchInput}
                  onChange={(e) => {
                    setSearchInput(e.target.value);
                  }}
                  className="pl-9"
                  data-testid="spines-search"
                />
              </div>
              <Select value={cluster} onValueChange={handleClusterChange}>
                <SelectTrigger
                  aria-label="Filter spines by national cluster"
                  className="w-full sm:w-[220px] sm:max-w-[45vw]"
                  data-testid="spines-cluster-filter"
                >
                  <SelectValue placeholder="National Cluster" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="ALL">All Clusters</SelectItem>
                  {CLUSTER_TAXONOMY.map((c) => (
                    <SelectItem key={c.cluster} value={c.cluster}>
                      {c.cluster}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Select value={pathway} onValueChange={handlePathwayChange}>
                <SelectTrigger
                  aria-label="Filter spines by national pathway"
                  className="w-full sm:w-[220px] sm:max-w-[45vw]"
                  data-testid="spines-pathway-filter"
                >
                  <SelectValue placeholder="National Pathway" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="ALL">All Pathways</SelectItem>
                  {pathwayOptions.map((p) => (
                    <SelectItem key={p} value={p}>
                      {p}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Select
                value={status}
                onValueChange={(v) => {
                  setOffset(0);
                  setStatus(v);
                }}
              >
                <SelectTrigger
                  aria-label="Filter spines by status"
                  className="w-full sm:w-[160px] sm:max-w-[45vw]"
                  data-testid="spines-status-filter"
                >
                  <SelectValue placeholder="Status" />
                </SelectTrigger>
                <SelectContent>
                  {statusFilters.map((s) => (
                    <SelectItem key={s} value={s}>
                      {s === "ALL" ? "All Statuses" : formatSpineStatus(s)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Button
                variant="ghost"
                size="sm"
                className="self-start sm:self-auto"
                onClick={clearFilters}
                data-testid="spines-clear"
              >
                Clear
              </Button>
            </div>
            <p className="text-sm text-muted-foreground mt-3">
              {isLoading
                ? "Loading…"
                : `${total} spine${total !== 1 ? "s" : ""} found`}
              {isFetching && !isLoading ? " · refreshing…" : ""}
            </p>
          </CardContent>
        </Card>

        {isLoading ? (
          <Card>
            <CardContent className="p-0">
              <TableSkeleton columns={7} rows={8} />
            </CardContent>
          </Card>
        ) : error ? (
          <p className="text-destructive">Failed to load spines.</p>
        ) : (
          <>
            <Card>
              <CardContent className="p-0">
                <div className="max-h-[50vh] overflow-y-auto md:max-h-none md:overflow-visible">
                  <Table>
                    <TableHeader>
                      <TableRow className="hover:bg-transparent">
                        <TableHead className="text-xs font-semibold uppercase">
                          Spine Name
                        </TableHead>
                        <TableHead className="text-xs font-semibold uppercase">
                          National Cluster
                        </TableHead>
                        <TableHead className="text-xs font-semibold uppercase">
                          National Pathway
                        </TableHead>
                        <TableHead className="text-xs font-semibold uppercase">
                          Status
                        </TableHead>
                        <TableHead className="text-xs font-semibold uppercase">
                          Created By
                        </TableHead>
                        <TableHead className="text-xs font-semibold uppercase">
                          Last Updated
                        </TableHead>
                        <TableHead className="text-xs font-semibold uppercase text-center">
                          Actions
                        </TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {items.length === 0 ? (
                        <TableRow>
                          <TableCell
                            colSpan={7}
                            className="h-24 text-center text-muted-foreground"
                          >
                            No spines match the current filters.
                            {canCreate && (
                              <>
                                {" "}
                                <AppLink
                                  href="/spines/new"
                                  className="text-primary underline"
                                >
                                  Create Spine
                                </AppLink>
                              </>
                            )}
                          </TableCell>
                        </TableRow>
                      ) : (
                        items.map((spine) => (
                          <TableRow
                            key={spine.id}
                            className="hover:bg-muted/40"
                          >
                            <TableCell>
                              <AppLink
                                href={`/spines/${spine.id}/`}
                                className="font-medium text-sm hover:underline"
                                data-testid={`spine-link-${spine.id}`}
                              >
                                {spine.name}
                              </AppLink>
                            </TableCell>
                            <TableCell className="text-sm text-muted-foreground">
                              {spine.cluster}
                            </TableCell>
                            <TableCell className="text-sm text-muted-foreground">
                              {spine.pathway}
                            </TableCell>
                            <TableCell>
                              <div className="flex flex-wrap items-center gap-1.5">
                                <StatusBadge status={spine.status} />
                                <EnrichmentBadge
                                  status={
                                    spine.status === "GENERATING"
                                      ? null
                                      : spine.enrichment_status
                                  }
                                />
                                <UnpackBadge
                                  status={spine.unpack_status}
                                  committedBatches={
                                    spine.unpack_committed_batches
                                  }
                                  totalBatches={spine.unpack_total_batches}
                                  subject={spine.unpack_subject}
                                />
                              </div>
                            </TableCell>
                            <TableCell className="text-sm text-muted-foreground">
                              {displayUserName(spine.created_by_name)}
                            </TableCell>
                            <TableCell className="text-sm text-muted-foreground">
                              {formatUpdated(spine.updated_at)}
                            </TableCell>
                            <TableCell className="text-center">
                              <DropdownMenu>
                                <DropdownMenuTrigger asChild>
                                  <Button
                                    type="button"
                                    variant="ghost"
                                    size="icon"
                                    className="h-8 w-8"
                                    aria-label={`Actions for ${spine.name}`}
                                    data-testid={`spine-actions-${spine.id}`}
                                  >
                                    <MoreHorizontal className="h-4 w-4" />
                                  </Button>
                                </DropdownMenuTrigger>
                                <DropdownMenuContent align="end">
                                  <DropdownMenuItem asChild>
                                    <AppLink
                                      href={`/spines/${spine.id}/`}
                                      data-testid={`spine-view-${spine.id}`}
                                      className="cursor-pointer"
                                    >
                                      <Eye className="h-4 w-4 mr-2" /> View
                                    </AppLink>
                                  </DropdownMenuItem>
                                  {canCreate &&
                                    [
                                      "DRAFT",
                                      "GENERATED",
                                      "CHANGES_REQUESTED",
                                    ].includes(spine.status) &&
                                    (isAdmin ||
                                      (role === "CREATOR" &&
                                        spine.created_by === userId)) && (
                                      <DropdownMenuItem asChild>
                                        <AppLink
                                          href={`/spines/new/?edit=${spine.id}`}
                                          data-testid={`spine-edit-${spine.id}`}
                                          className="cursor-pointer"
                                        >
                                          <Pencil className="h-4 w-4 mr-2" />{" "}
                                          Edit
                                        </AppLink>
                                      </DropdownMenuItem>
                                    )}
                                </DropdownMenuContent>
                              </DropdownMenu>
                            </TableCell>
                          </TableRow>
                        ))
                      )}
                    </TableBody>
                  </Table>
                </div>
                <div className="sticky bottom-0 z-10 flex flex-col gap-3 border-t bg-card px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-5 md:static">
                  <p className="text-sm text-muted-foreground">
                    {Math.min(offset + 1, total)}–
                    {Math.min(offset + PAGE_SIZE, total)} of {total}
                  </p>
                  {hasMultiplePages && (
                    <div className="grid grid-cols-2 gap-2 sm:flex">
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={offset === 0}
                        onClick={() =>
                          setOffset(Math.max(0, offset - PAGE_SIZE))
                        }
                      >
                        Previous
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={offset + PAGE_SIZE >= total}
                        onClick={() => setOffset(offset + PAGE_SIZE)}
                      >
                        Next
                      </Button>
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>
          </>
        )}
      </div>
    </AppShell>
  );
}
