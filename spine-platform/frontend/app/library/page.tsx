"use client";

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { AppLink } from "@/components/app-link";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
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
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import {
  useDeleteLibrarySource,
  useRegisterLibrarySource,
  useStartLibraryCrawl,
  useUploadLibrarySource,
  useLibrarySources,
} from "@/hooks/use-api";
import { ApiError } from "@/lib/api-client";
import { handleApiError } from "@/lib/errors";
import {
  LIBRARY_STATES,
  crawlStatusClassName,
  crawlStatusVariant,
  libraryStatusLabel,
} from "@/lib/library-sources";
import { CLUSTER_TAXONOMY } from "@/lib/taxonomy";
import { cn } from "@/lib/utils";
import { useIdentity } from "@/providers/identity-provider";
import type { LibrarySourceCategory, LibrarySourceRecord } from "@/types/api";
import {
  Eye,
  FileText,
  MoreHorizontal,
  Plus,
  RefreshCw,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { toast } from "sonner";

const TABS: { id: "" | LibrarySourceCategory; label: string }[] = [
  { id: "", label: "All Sources" },
  { id: "STATE_STANDARD", label: "State Standards" },
  { id: "ADVANCE_CTE", label: "Advance CTE" },
  { id: "CERTIFICATE", label: "Certificates / Credentials" },
];

const STATUSES = [
  "",
  "DRAFT",
  "PENDING",
  "QUEUED",
  "CRAWLING",
  "COMPLETED",
  "PARTIALLY_COMPLETED",
  "FAILED",
];
const autoStartedCrawls = new Set<string>();
const ALL_FILTERS = "__all__";
const SELECT_PLACEHOLDER = "__select__";
const SOURCE_FILE_EXTENSIONS = ["pdf", "docx", "rtf", "txt", "xlsx"];

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function isSupportedSourceFile(file: File): boolean {
  const extension = file.name.split(".").pop()?.toLowerCase();
  return Boolean(extension && SOURCE_FILE_EXTENSIONS.includes(extension));
}

export default function SourceLibraryPage() {
  const { role } = useIdentity();
  const canMutate = role === "CREATOR" || role === "ADMIN";
  const [category, setCategory] = useState<"" | LibrarySourceCategory>("");
  const [status, setStatus] = useState("");
  const [stateKey, setStateKey] = useState("");
  const [filterCluster, setFilterCluster] = useState("");
  const [filterPathway, setFilterPathway] = useState("");
  const [search, setSearch] = useState("");
  const [adding, setAdding] = useState(false);
  const [prefill, setPrefill] = useState<LibraryPrefill | null>(null);
  const filterPathways =
    CLUSTER_TAXONOMY.find((item) => item.cluster === filterCluster)?.pathways ??
    [];
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("register") !== "1") return;
    const requested = params.get("category");
    const category: LibrarySourceCategory =
      requested === "ADVANCE_CTE" ||
      requested === "CERTIFICATE" ||
      requested === "STATE_STANDARD"
        ? requested
        : "STATE_STANDARD";
    // eslint-disable-next-line react-hooks/set-state-in-effect -- prefill from the URL once on mount
    setPrefill({
      category,
      name: params.get("name") || "",
      sourceKey: params.get("source_key") || "texas",
      url: params.get("url") || "",
      foundation: params.get("foundation_standards") || "",
      target: params.get("target_credentials") || "",
      blueprint: params.get("credential_blueprint") || "",
    });
    setAdding(true);
  }, []);
  const filters = {
    ...(category ? { category } : {}),
    ...(status ? { crawl_status: status } : {}),
    ...(stateKey ? { source_key: stateKey } : {}),
    ...(filterCluster ? { cluster: filterCluster } : {}),
    ...(filterPathway ? { pathway: filterPathway } : {}),
    ...(search.trim() ? { q: search.trim() } : {}),
  };
  const sources = useLibrarySources(filters);
  const remove = useDeleteLibrarySource();
  const crawl = useStartLibraryCrawl();
  const [pendingDelete, setPendingDelete] =
    useState<LibrarySourceRecord | null>(null);
  const [runningIds, setRunningIds] = useState<string[]>([]);

  async function beginCrawl(source: LibrarySourceRecord) {
    setRunningIds((current) =>
      current.includes(source.id) ? current : [...current, source.id],
    );
    try {
      const result = await crawl.mutateAsync({ sourceId: source.id, body: {} });
      toast.success("Crawl finished", {
        description: `${source.name} is ${libraryStatusLabel(result.crawl_status, result.is_active)}`,
      });
    } catch (err) {
      if (!(err instanceof ApiError && err.status === 409)) handleApiError(err);
    } finally {
      setRunningIds((current) => current.filter((id) => id !== source.id));
    }
  }

  const waitingIds = (sources.data?.items ?? [])
    .filter(
      (source) =>
        source.is_active &&
        (source.crawl_status === "PENDING" || source.crawl_status === "DRAFT"),
    )
    .map((source) => source.id)
    .join(",");

  useEffect(() => {
    if (!canMutate || !waitingIds) return;
    const items = sources.data?.items ?? [];
    for (const id of waitingIds.split(",")) {
      if (autoStartedCrawls.has(id)) continue;
      const source = items.find((item) => item.id === id);
      if (!source) continue;
      autoStartedCrawls.add(id);
      // eslint-disable-next-line react-hooks/set-state-in-effect -- prefill from the URL once on mount
      void beginCrawl(source);
    }
    // waitingIds is the list of saved sources that still need a crawl.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [canMutate, waitingIds]);

  async function confirmDelete() {
    if (!pendingDelete) return;
    try {
      await remove.mutateAsync(pendingDelete.id);
      toast.success("Source deleted");
      setPendingDelete(null);
    } catch (err) {
      handleApiError(err);
      setPendingDelete(null);
    }
  }

  return (
    <AppShell>
      <PageHeader
        title="Source Library"
        subtitle="Register, crawl, and reuse standards and credentials across spines"
        breadcrumbs={[{ label: "Source Library" }]}
        actions={
          canMutate ? (
            <Button
              type="button"
              onClick={() => setAdding(true)}
              data-testid="library-add"
            >
              <Plus className="mr-2 h-4 w-4" aria-hidden="true" />
              Add source
            </Button>
          ) : null
        }
      />
      <Dialog open={adding && canMutate} onOpenChange={setAdding}>
        <DialogContent
          className="flex max-h-[90vh] max-w-3xl flex-col gap-0 overflow-hidden p-0"
          overlayClassName="bg-black/40 backdrop-blur-sm"
          data-testid="library-add-dialog"
        >
          <DialogHeader className="shrink-0 border-b px-5 py-4 pr-12">
            <DialogTitle>Add source</DialogTitle>
            <DialogDescription>
              Register a source URL, upload a file, and assign its cluster and
              pathway.
            </DialogDescription>
          </DialogHeader>
          <AddSourceForm initial={prefill} />
        </DialogContent>
      </Dialog>
      <div className="space-y-4 p-6">
        {role === "VIEWER" ? (
          <p
            className="text-sm text-muted-foreground"
            data-testid="library-forbidden"
          >
            You do not have access to Source Library.
          </p>
        ) : (
          <>
            <div
              className="flex flex-wrap gap-2"
              role="tablist"
              aria-label="Source categories"
            >
              {TABS.map((tab) => (
                <Button
                  key={tab.id || "all"}
                  type="button"
                  role="tab"
                  aria-selected={category === tab.id}
                  variant={category === tab.id ? "default" : "outline"}
                  size="sm"
                  onClick={() => setCategory(tab.id)}
                  data-testid={`library-tab-${tab.id || "all"}`}
                >
                  {tab.label}
                </Button>
              ))}
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4 2xl:grid-cols-[minmax(18rem,1.45fr)_minmax(10rem,0.7fr)_minmax(10rem,0.7fr)_minmax(13rem,1fr)_minmax(13rem,1fr)]">
              <Input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search name or URL"
                className="w-full"
                aria-label="Search sources"
                data-testid="library-search"
              />
              <Select
                value={status || ALL_FILTERS}
                onValueChange={(value) =>
                  setStatus(value === ALL_FILTERS ? "" : value)
                }
              >
                <SelectTrigger
                  aria-label="Crawl status"
                  data-testid="library-status-filter"
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {STATUSES.map((value) => (
                    <SelectItem
                      key={value || "any"}
                      value={value || ALL_FILTERS}
                    >
                      {value ? libraryStatusLabel(value) : "Any crawl status"}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Select
                value={stateKey || ALL_FILTERS}
                onValueChange={(value) =>
                  setStateKey(value === ALL_FILTERS ? "" : value)
                }
              >
                <SelectTrigger
                  aria-label="State"
                  data-testid="library-state-filter"
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL_FILTERS}>Any state</SelectItem>
                  <SelectItem value="advance_cte">Advance CTE</SelectItem>
                  <SelectItem value="certificate">Certificates</SelectItem>
                  {LIBRARY_STATES.map((state) => (
                    <SelectItem key={state.key} value={state.key}>
                      {state.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Select
                value={filterCluster || ALL_FILTERS}
                onValueChange={(value) => {
                  setFilterCluster(value === ALL_FILTERS ? "" : value);
                  setFilterPathway("");
                }}
              >
                <SelectTrigger
                  aria-label="K12 cluster"
                  data-testid="library-cluster-filter"
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL_FILTERS}>Any cluster</SelectItem>
                  {CLUSTER_TAXONOMY.map((item) => (
                    <SelectItem key={item.cluster} value={item.cluster}>
                      {item.cluster}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Select
                value={
                  !filterCluster
                    ? SELECT_PLACEHOLDER
                    : filterPathway || ALL_FILTERS
                }
                onValueChange={(value) =>
                  setFilterPathway(
                    value === ALL_FILTERS || value === SELECT_PLACEHOLDER
                      ? ""
                      : value,
                  )
                }
                disabled={!filterCluster}
              >
                <SelectTrigger
                  aria-label="K12 pathway"
                  data-testid="library-pathway-filter"
                >
                  <SelectValue
                    placeholder={
                      filterCluster
                        ? "Any pathway"
                        : "Select a cluster first..."
                    }
                  />
                </SelectTrigger>
                <SelectContent>
                  {!filterCluster ? (
                    <SelectItem value={SELECT_PLACEHOLDER}>
                      Select a cluster first...
                    </SelectItem>
                  ) : (
                    <SelectItem value={ALL_FILTERS}>Any pathway</SelectItem>
                  )}
                  {filterPathways.map((pathway) => (
                    <SelectItem key={pathway} value={pathway}>
                      {pathway}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <Card>
              <CardContent className="p-0">
                {sources.isLoading ? (
                  <p
                    className="p-6 text-sm text-muted-foreground"
                    data-testid="library-loading"
                  >
                    Loading sources…
                  </p>
                ) : sources.isError ? (
                  <p
                    className="p-6 text-sm text-destructive"
                    data-testid="library-error"
                  >
                    Source Library could not be loaded.
                  </p>
                ) : (sources.data?.items.length || 0) === 0 ? (
                  <p
                    className="p-6 text-sm text-muted-foreground"
                    data-testid="library-empty"
                  >
                    No sources match these filters.
                  </p>
                ) : (
                  <Table
                    dragToPan
                    className="min-w-[82rem] table-fixed"
                    data-testid="library-table"
                  >
                    <colgroup>
                      <col className="w-[17rem]" />
                      <col className="w-[10rem]" />
                      <col className="w-[13rem]" />
                      <col className="w-[13rem]" />
                      <col className="w-[24rem]" />
                      <col className="w-[9rem]" />
                      <col className="w-[6rem]" />
                      {canMutate ? <col className="w-[5rem]" /> : null}
                    </colgroup>
                    <TableHeader>
                      <TableRow className="bg-muted/40 hover:bg-muted/40">
                        <TableHead className="whitespace-nowrap text-xs font-semibold uppercase tracking-wide text-foreground">
                          Name
                        </TableHead>
                        <TableHead className="whitespace-nowrap text-xs font-semibold uppercase tracking-wide text-foreground">
                          Category
                        </TableHead>
                        <TableHead className="whitespace-nowrap text-xs font-semibold uppercase tracking-wide text-foreground">
                          Cluster
                        </TableHead>
                        <TableHead className="whitespace-nowrap text-xs font-semibold uppercase tracking-wide text-foreground">
                          Pathway
                        </TableHead>
                        <TableHead className="whitespace-nowrap text-xs font-semibold uppercase tracking-wide text-foreground">
                          Location
                        </TableHead>
                        <TableHead className="whitespace-nowrap text-center text-xs font-semibold uppercase tracking-wide text-foreground">
                          Crawl
                        </TableHead>
                        <TableHead className="whitespace-nowrap text-center text-xs font-semibold uppercase tracking-wide text-foreground">
                          Items
                        </TableHead>
                        {canMutate ? (
                          <TableHead
                            className="sticky right-0 z-20 whitespace-nowrap bg-[color-mix(in_srgb,hsl(var(--muted))_40%,hsl(var(--card)))] text-center text-xs font-semibold uppercase tracking-wide text-foreground shadow-[-8px_0_8px_-8px_rgba(15,23,42,0.18)]"
                            data-testid="library-actions-header"
                          >
                            Actions
                          </TableHead>
                        ) : null}
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {sources.data?.items.map((source) => (
                        <SourceRow
                          key={source.id}
                          source={source}
                          canDelete={canMutate}
                          onDelete={() => setPendingDelete(source)}
                          onCrawl={() => void beginCrawl(source)}
                          crawling={runningIds.includes(source.id)}
                        />
                      ))}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>
          </>
        )}
      </div>
      <AlertDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => {
          if (!open) setPendingDelete(null);
        }}
      >
        <AlertDialogContent data-testid="library-delete-dialog">
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this source?</AlertDialogTitle>
            <AlertDialogDescription>
              {pendingDelete
                ? `${pendingDelete.name} will be removed from Source Library. A source pinned to a spine version cannot be deleted.`
                : ""}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel data-testid="library-delete-cancel">
              Cancel
            </AlertDialogCancel>
            <AlertDialogAction
              data-testid="library-delete-confirm"
              disabled={remove.isPending}
              onClick={(event) => {
                event.preventDefault();
                void confirmDelete();
              }}
            >
              Delete source
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </AppShell>
  );
}

function rowCrawlLabel(source: LibrarySourceRecord): "Crawl" | "Retry" | null {
  if (!source.is_active) return null;
  if (source.crawl_status === "FAILED") return "Retry";
  if (source.crawl_status === "DRAFT" || source.crawl_status === "PENDING")
    return "Crawl";
  return null;
}

function SourceRow({
  source,
  canDelete,
  onDelete,
  onCrawl,
  crawling,
}: {
  source: LibrarySourceRecord;
  canDelete: boolean;
  onDelete: () => void;
  onCrawl: () => void;
  crawling: boolean;
}) {
  const crawlLabel = rowCrawlLabel(source);
  const location = source.url || source.original_filename || "—";
  return (
    <TableRow
      className="group hover:bg-muted/40"
      data-testid={`library-row-${source.id}`}
    >
      <TableCell className="min-w-0">
        <AppLink
          className="block truncate font-medium underline"
          href={`/library/${source.id}`}
          title={source.name}
        >
          {source.name}
        </AppLink>
        {source.error_detail ? (
          <p className="mt-1 max-w-md truncate text-xs text-destructive">
            {source.error_detail}
          </p>
        ) : null}
      </TableCell>
      <TableCell className="whitespace-nowrap">
        {categoryLabel(source.category)}
      </TableCell>
      <TableCell
        className="truncate"
        title={String(source.metadata?.cluster || "—")}
      >
        {String(source.metadata?.cluster || "—")}
      </TableCell>
      <TableCell
        className="truncate"
        title={String(source.metadata?.pathway || "—")}
      >
        {String(source.metadata?.pathway || "—")}
      </TableCell>
      <TableCell className="truncate" title={location}>
        {location}
      </TableCell>
      <TableCell className="text-center">
        <Badge
          variant={
            crawling
              ? "secondary"
              : crawlStatusVariant(source.crawl_status, source.is_active)
          }
          className={
            crawling
              ? undefined
              : crawlStatusClassName(source.crawl_status, source.is_active)
          }
        >
          {crawling
            ? "Crawling"
            : libraryStatusLabel(source.crawl_status, source.is_active)}
        </Badge>
      </TableCell>
      <TableCell className="text-center tabular-nums">
        {source.item_count ?? "—"}
      </TableCell>
      {canDelete ? (
        <TableCell
          className="sticky right-0 z-10 bg-card shadow-[-8px_0_8px_-8px_rgba(15,23,42,0.18)] group-hover:bg-[color-mix(in_srgb,hsl(var(--muted))_40%,hsl(var(--card)))]"
          data-testid={`library-actions-${source.id}`}
        >
          <div className="flex items-center justify-center">
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="h-8 w-8"
                  aria-label={`Actions for ${source.name}`}
                  data-testid={`library-actions-trigger-${source.id}`}
                >
                  <MoreHorizontal className="h-4 w-4" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem asChild>
                  <AppLink
                    href={`/library/${source.id}`}
                    className="cursor-pointer"
                    aria-label={`View ${source.name}`}
                    data-testid={`library-view-${source.id}`}
                  >
                    <Eye className="mr-2 h-4 w-4" /> View
                  </AppLink>
                </DropdownMenuItem>
                {crawlLabel && !crawling ? (
                  <DropdownMenuItem
                    className="cursor-pointer"
                    onClick={onCrawl}
                    data-testid={`library-crawl-${source.id}`}
                  >
                    <RefreshCw className="mr-2 h-4 w-4" /> {crawlLabel}
                  </DropdownMenuItem>
                ) : null}
                <DropdownMenuItem
                  className="cursor-pointer text-destructive focus:text-destructive"
                  onClick={onDelete}
                  data-testid={`library-delete-${source.id}`}
                >
                  <Trash2 className="mr-2 h-4 w-4" /> Delete
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </TableCell>
      ) : null}
    </TableRow>
  );
}

function categoryLabel(category: LibrarySourceCategory): string {
  if (category === "STATE_STANDARD") return "State Standards";
  if (category === "ADVANCE_CTE") return "Advance CTE";
  return "Certificate";
}

type LibraryPrefill = {
  category: LibrarySourceCategory;
  name: string;
  sourceKey: string;
  url: string;
  foundation: string;
  target: string;
  blueprint: string;
};

function RequiredLabel({
  htmlFor,
  children,
}: {
  htmlFor: string;
  children: ReactNode;
}) {
  return (
    <Label htmlFor={htmlFor}>
      {children}
      <span className="ml-1 text-destructive" aria-hidden="true">
        *
      </span>
      <span className="sr-only"> (required)</span>
    </Label>
  );
}

function AddSourceForm({ initial }: { initial?: LibraryPrefill | null }) {
  const register = useRegisterLibrarySource();
  const upload = useUploadLibrarySource();
  const [category, setCategory] = useState<LibrarySourceCategory>(
    initial?.category || "STATE_STANDARD",
  );
  const [name, setName] = useState(initial?.name || "");
  const [description, setDescription] = useState("");
  const [sourceKey, setSourceKey] = useState(initial?.sourceKey || "texas");
  const [cluster, setCluster] = useState("");
  const [pathway, setPathway] = useState("");
  const [url, setUrl] = useState(initial?.url || "");
  const [file, setFile] = useState<File | null>(null);
  const [fileKey, setFileKey] = useState(0);
  const [dragging, setDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [foundation, setFoundation] = useState(initial?.foundation || "");
  const [target, setTarget] = useState(initial?.target || "");
  const [blueprint, setBlueprint] = useState(initial?.blueprint || "");
  const busy = register.isPending || upload.isPending;
  const needsState = category === "STATE_STANDARD";
  const needsCredential = category === "CERTIFICATE";
  const pathways =
    CLUSTER_TAXONOMY.find((item) => item.cluster === cluster)?.pathways ?? [];

  function selectFile(selectedFile: File) {
    if (!isSupportedSourceFile(selectedFile)) {
      toast.error("Choose a PDF, DOCX, RTF, TXT, or XLSX file");
      return;
    }
    setFile(selectedFile);
  }

  const payload = useMemo(
    () => ({
      category,
      name,
      description: description || null,
      source_key: needsState
        ? sourceKey
        : category === "ADVANCE_CTE"
          ? "advance_cte"
          : "certificate",
      url: url || null,
      cluster,
      pathway,
      ...(needsCredential
        ? {
            foundation_standards: foundation || null,
            target_credentials: target || null,
            credential_blueprint: blueprint || null,
          }
        : {}),
    }),
    [
      blueprint,
      category,
      cluster,
      description,
      foundation,
      name,
      needsCredential,
      needsState,
      pathway,
      sourceKey,
      target,
      url,
    ],
  );

  async function submit() {
    if (!cluster || !pathway) {
      toast.error("Select a cluster and pathway");
      return;
    }
    try {
      if (file) {
        const form = new FormData();
        form.set("category", category);
        form.set("name", name);
        form.set("file", file);
        form.set("source_key", String(payload.source_key));
        form.set("cluster", cluster);
        form.set("pathway", pathway);
        if (description) form.set("description", description);
        if (url) form.set("url", url);
        if (foundation) form.set("foundation_standards", foundation);
        if (target) form.set("target_credentials", target);
        if (blueprint) form.set("credential_blueprint", blueprint);
        const created = await upload.mutateAsync(form);
        toast.success("Crawl started", {
          description: `${created.name} is being read in the background. You can add another source.`,
        });
      } else {
        const created = await register.mutateAsync(payload);
        toast.success("Crawl started", {
          description: `${created.name} is being read in the background. You can add another source.`,
        });
      }
      setName("");
      setDescription("");
      setUrl("");
      setFile(null);
      setFileKey((current) => current + 1);
    } catch (err) {
      handleApiError(err);
    }
  }

  return (
    <div
      className="flex min-h-0 flex-1 flex-col"
      data-testid="library-add-form"
    >
      <div className="grid min-h-0 gap-3 overflow-y-auto p-5 sm:grid-cols-2">
        <div className="space-y-1.5">
          <RequiredLabel htmlFor="library-category">Category</RequiredLabel>
          <Select
            value={category}
            onValueChange={(value) =>
              setCategory(value as LibrarySourceCategory)
            }
          >
            <SelectTrigger
              id="library-category"
              aria-required="true"
              data-testid="library-add-category"
            >
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="STATE_STANDARD">State Standards</SelectItem>
              <SelectItem value="ADVANCE_CTE">Advance CTE</SelectItem>
              <SelectItem value="CERTIFICATE">
                Certificates / Credentials
              </SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <RequiredLabel htmlFor="library-name">Name</RequiredLabel>
          <Input
            id="library-name"
            aria-required="true"
            value={name}
            onChange={(event) => setName(event.target.value)}
            data-testid="library-add-name"
          />
        </div>
        <div className="space-y-1.5">
          <RequiredLabel htmlFor="library-add-cluster">
            K12 Cluster
          </RequiredLabel>
          <Select
            value={cluster || SELECT_PLACEHOLDER}
            onValueChange={(value) => {
              setCluster(value === SELECT_PLACEHOLDER ? "" : value);
              setPathway("");
            }}
          >
            <SelectTrigger
              id="library-add-cluster"
              aria-required="true"
              data-testid="library-add-cluster"
            >
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={SELECT_PLACEHOLDER}>
                Select a cluster...
              </SelectItem>
              {CLUSTER_TAXONOMY.map((item) => (
                <SelectItem key={item.cluster} value={item.cluster}>
                  {item.cluster}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <RequiredLabel htmlFor="library-add-pathway">
            K12 Pathway
          </RequiredLabel>
          <Select
            value={pathway || SELECT_PLACEHOLDER}
            disabled={!cluster}
            onValueChange={(value) =>
              setPathway(value === SELECT_PLACEHOLDER ? "" : value)
            }
          >
            <SelectTrigger
              id="library-add-pathway"
              aria-required="true"
              data-testid="library-add-pathway"
            >
              <SelectValue
                placeholder={
                  cluster ? "Select a pathway..." : "Select a cluster first..."
                }
              />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={SELECT_PLACEHOLDER}>
                {cluster ? "Select a pathway..." : "Select a cluster first..."}
              </SelectItem>
              {pathways.map((item) => (
                <SelectItem key={item} value={item}>
                  {item}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        {needsState ? (
          <div className="space-y-1.5">
            <RequiredLabel htmlFor="library-state">State</RequiredLabel>
            <Select value={sourceKey} onValueChange={setSourceKey}>
              <SelectTrigger
                id="library-state"
                aria-required="true"
                data-testid="library-add-state"
              >
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {LIBRARY_STATES.map((state) => (
                  <SelectItem key={state.key} value={state.key}>
                    {state.name} ({state.code})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        ) : null}
        <div className={`space-y-1.5 ${needsState ? "" : "sm:col-span-2"}`}>
          <Label htmlFor="library-url">Source URL</Label>
          <Input
            id="library-url"
            type="url"
            value={url}
            onChange={(event) => setUrl(event.target.value)}
            data-testid="library-add-url"
          />
        </div>
        <div className="space-y-1.5 sm:col-span-2">
          <Label htmlFor="library-description">Description</Label>
          <Textarea
            id="library-description"
            className="min-h-20"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </div>
        {needsCredential ? (
          <>
            <div className="space-y-1.5">
              <Label htmlFor="library-foundation">Foundation standards</Label>
              <Input
                id="library-foundation"
                value={foundation}
                onChange={(event) => setFoundation(event.target.value)}
                data-testid="library-add-foundation"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="library-target">Target credential</Label>
              <Input
                id="library-target"
                value={target}
                onChange={(event) => setTarget(event.target.value)}
                data-testid="library-add-target"
              />
            </div>
            <div className="space-y-1.5 sm:col-span-2">
              <Label htmlFor="library-blueprint">Blueprint URL</Label>
              <Input
                id="library-blueprint"
                value={blueprint}
                onChange={(event) => setBlueprint(event.target.value)}
                data-testid="library-add-blueprint"
              />
            </div>
          </>
        ) : null}
        <div className="space-y-1.5 sm:col-span-2">
          <Label htmlFor="library-file">Source file</Label>
          <div
            onDragOver={(event) => {
              event.preventDefault();
              if (!busy) setDragging(true);
            }}
            onDragLeave={(event) => {
              if (
                !event.currentTarget.contains(
                  event.relatedTarget as Node | null,
                )
              ) {
                setDragging(false);
              }
            }}
            onDrop={(event) => {
              event.preventDefault();
              setDragging(false);
              if (busy) return;
              const droppedFile = event.dataTransfer.files?.[0];
              if (droppedFile) selectFile(droppedFile);
            }}
          >
            <input
              ref={fileInputRef}
              id="library-file"
              type="file"
              key={fileKey}
              className="sr-only"
              tabIndex={-1}
              accept=".pdf,.docx,.rtf,.txt,.xlsx,application/pdf,application/rtf,text/plain"
              data-testid="library-add-file"
              onChange={(event) => {
                const selectedFile = event.target.files?.[0];
                if (selectedFile) selectFile(selectedFile);
                event.target.value = "";
              }}
            />
            {file ? (
              <div
                className={cn(
                  "flex items-center gap-3 rounded-md border bg-muted/20 p-2.5 transition-colors",
                  dragging && "border-primary bg-primary/[0.04]",
                )}
                data-testid="library-add-selected-file"
              >
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary">
                  <FileText className="h-4 w-4" aria-hidden="true" />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium" title={file.name}>
                    {file.name}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {formatFileSize(file.size)}
                  </p>
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="shrink-0"
                  disabled={busy}
                  onClick={() => fileInputRef.current?.click()}
                >
                  Replace
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="h-8 w-8 shrink-0"
                  disabled={busy}
                  onClick={() => setFile(null)}
                  aria-label={`Remove ${file.name}`}
                >
                  <X className="h-4 w-4" />
                </Button>
              </div>
            ) : (
              <button
                type="button"
                className={cn(
                  "flex w-full flex-col items-center gap-1.5 rounded-md border border-dashed px-4 py-4 text-center transition-colors hover:border-primary/50 hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
                  dragging
                    ? "border-primary bg-primary/[0.04]"
                    : "border-input",
                )}
                disabled={busy}
                onClick={() => fileInputRef.current?.click()}
                data-testid="library-add-file-dropzone"
              >
                <span className="flex h-8 w-8 items-center justify-center rounded-full bg-primary/10 text-primary">
                  <Upload
                    className="h-4 w-4"
                    aria-hidden="true"
                    data-testid="library-add-file-icon"
                  />
                </span>
                <span className="text-sm font-medium">
                  Drag and drop your file here, or{" "}
                  <span className="text-primary">browse</span>
                </span>
                <span className="text-xs text-muted-foreground">
                  PDF, DOCX, RTF, TXT, or XLSX
                </span>
              </button>
            )}
          </div>
          <p className="text-xs text-muted-foreground">
            Provide a URL, a file, or both. Saving starts the crawl in the
            background, so you can add another source while a long file is still
            being read. A failed crawl can be retried from the row.
          </p>
        </div>
      </div>
      <div className="flex shrink-0 justify-end border-t bg-muted/20 px-5 py-3">
        <Button
          type="button"
          onClick={() => void submit()}
          disabled={busy || !name.trim() || !cluster || !pathway}
          data-testid="library-add-submit"
        >
          {busy ? "Saving…" : "Save source"}
        </Button>
      </div>
    </div>
  );
}
