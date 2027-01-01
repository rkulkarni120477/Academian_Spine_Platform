/** Register typed Create Spine URLs in Source Library and wait until each crawl is usable. */

import { ApiError, api } from "@/lib/api-client";
import {
  expandUrlTokens,
  isHttpUrl,
  normalizeUrlKey,
  stripUrlQuotes,
} from "@/lib/source-inputs";
import type { LibrarySourceRecord, SourceLinkKey } from "@/types/api";

export type StateLinkKey = Exclude<SourceLinkKey, "advance_cte">;

export type CredentialSetInput = {
  foundationStandards: string;
  targetCredentials: string;
  credentialBlueprint: string;
};

export type EnsureFormSlice = {
  cluster: string;
  pathway: string;
  sourceLinks: Record<SourceLinkKey, string>;
  urlLists: Partial<Record<SourceLinkKey, string[]>>;
  states: StateLinkKey[];
  libraryCredentialIds: string[];
  libraryAdvanceIds: string[];
  libraryStateIds: Partial<Record<StateLinkKey, string[]>>;
  credentialSets: CredentialSetInput[];
};

export type EnsureLibraryResult = {
  form: EnsureFormSlice;
  libraryItems: LibrarySourceRecord[];
};

export type EnsureLibraryOptions = {
  post?: typeof api.post;
  get?: typeof api.get;
  patch?: typeof api.patch;
  sleep?: (ms: number) => Promise<void>;
  pollIntervalMs?: number;
  timeoutMs?: number;
  onProgress?: (label: string) => void;
  now?: () => number;
};

const DEFAULT_POLL_MS = 2_000;
const DEFAULT_TIMEOUT_MS = 15 * 60 * 1_000;

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function sourceLabel(key: SourceLinkKey, url: string): string {
  try {
    return (
      new URL(url).pathname.split("/").filter(Boolean).pop() ||
      new URL(url).hostname
    );
  } catch {
    return key;
  }
}

function urlsForKey(form: EnsureFormSlice, key: SourceLinkKey): string[] {
  const listed = form.urlLists[key] || [];
  const draftTokens = expandUrlTokens(form.sourceLinks[key] || "");
  const out: string[] = [];
  const seen = new Set<string>();
  for (const raw of [...listed, ...draftTokens]) {
    const url = stripUrlQuotes(raw);
    if (!isHttpUrl(url)) continue;
    const keyNorm = normalizeUrlKey(url);
    if (seen.has(keyNorm)) continue;
    seen.add(keyNorm);
    out.push(url);
  }
  return out;
}

function selectedIdsForKey(
  form: EnsureFormSlice,
  key: SourceLinkKey,
): string[] {
  if (key === "advance_cte") return form.libraryAdvanceIds;
  return form.libraryStateIds[key as StateLinkKey] || [];
}

function itemCoversUrl(
  item: LibrarySourceRecord | undefined,
  url: string,
): boolean {
  if (!item?.url) return false;
  return normalizeUrlKey(item.url) === normalizeUrlKey(url);
}

function libraryItemsCoverUrl(
  form: EnsureFormSlice,
  items: LibrarySourceRecord[],
  key: SourceLinkKey,
  url: string,
): boolean {
  const byId = new Map(items.map((item) => [item.id, item]));
  return selectedIdsForKey(form, key).some((id) =>
    itemCoversUrl(byId.get(id), url),
  );
}

function duplicateSourceId(error: unknown): string | null {
  if (!(error instanceof ApiError) || error.code !== "LIBRARY_DUPLICATE")
    return null;
  const details = error.details;
  if (!details || typeof details !== "object") return null;
  const id = (details as { library_source_id?: unknown }).library_source_id;
  return typeof id === "string" && id ? id : null;
}

function metaPair(record: LibrarySourceRecord): {
  cluster: string;
  pathway: string;
} {
  return {
    cluster: String(record.metadata?.cluster || "").trim(),
    pathway: String(record.metadata?.pathway || "").trim(),
  };
}

async function waitUntilUsable(
  sourceId: string,
  label: string,
  opts: Required<
    Pick<
      EnsureLibraryOptions,
      "get" | "sleep" | "pollIntervalMs" | "timeoutMs" | "now"
    >
  > &
    Pick<EnsureLibraryOptions, "onProgress">,
): Promise<LibrarySourceRecord> {
  const deadline = opts.now() + opts.timeoutMs;
  let last: LibrarySourceRecord | null = null;
  while (opts.now() < deadline) {
    opts.onProgress?.(label);
    last = await opts.get<LibrarySourceRecord>(
      `/api/v1/library-sources/${sourceId}`,
    );
    if (last.usable) return last;
    if (last.crawl_status === "FAILED") {
      throw new Error(last.error_detail || `${label} crawl failed.`);
    }
    await opts.sleep(opts.pollIntervalMs);
  }
  throw new Error(
    last?.error_detail ||
      `${label} is still being read. Wait for Source Library, then try again.`,
  );
}

async function ensureOneUrl(
  body: Record<string, unknown>,
  label: string,
  opts: {
    post: typeof api.post;
    get: typeof api.get;
    patch: typeof api.patch;
    sleep: (ms: number) => Promise<void>;
    pollIntervalMs: number;
    timeoutMs: number;
    now: () => number;
    onProgress?: (label: string) => void;
  },
): Promise<LibrarySourceRecord> {
  const cluster = String(body.cluster || "").trim();
  const pathway = String(body.pathway || "").trim();
  opts.onProgress?.(label);
  let created: LibrarySourceRecord;
  try {
    created = await opts.post<LibrarySourceRecord>(
      "/api/v1/library-sources",
      body,
    );
  } catch (error) {
    const existingId = duplicateSourceId(error);
    if (!existingId) throw error;
    created = await opts.get<LibrarySourceRecord>(
      `/api/v1/library-sources/${existingId}`,
    );
    const existing = metaPair(created);
    if (!existing.cluster || !existing.pathway) {
      created = await opts.patch<LibrarySourceRecord>(
        `/api/v1/library-sources/${existingId}`,
        {
          cluster,
          pathway,
        },
      );
    } else if (existing.cluster !== cluster || existing.pathway !== pathway) {
      throw new Error(
        `This URL is already in Source Library for ${existing.cluster} / ${existing.pathway}. Use that source or change the cluster and pathway on this spine.`,
      );
    }
  }
  if (created.usable) return created;
  return waitUntilUsable(created.id, label, opts);
}

/**
 * Register every typed http(s) URL that is not already pinned, wait for a usable crawl,
 * and return an updated form with those sources selected and the typed URL fields cleared.
 */
export async function ensureTypedLibrarySources(
  form: EnsureFormSlice,
  libraryItems: LibrarySourceRecord[],
  options: EnsureLibraryOptions = {},
): Promise<EnsureLibraryResult> {
  const post = options.post || api.post.bind(api);
  const get = options.get || api.get.bind(api);
  const patch = options.patch || api.patch.bind(api);
  const wait = options.sleep || sleep;
  const pollIntervalMs = options.pollIntervalMs ?? DEFAULT_POLL_MS;
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const now = options.now || (() => Date.now());
  const onProgress = options.onProgress;
  const callOpts = {
    post,
    get,
    patch,
    sleep: wait,
    pollIntervalMs,
    timeoutMs,
    now,
    onProgress,
  };
  const cluster = form.cluster.trim();
  const pathway = form.pathway.trim();
  if (!cluster || !pathway) {
    throw new Error(
      "Select a cluster and pathway before registering source URLs.",
    );
  }

  let items = [...libraryItems];
  const next: EnsureFormSlice = {
    ...form,
    cluster,
    pathway,
    sourceLinks: { ...form.sourceLinks },
    urlLists: { ...form.urlLists },
    states: [...form.states],
    libraryCredentialIds: [...form.libraryCredentialIds],
    libraryAdvanceIds: [...form.libraryAdvanceIds],
    libraryStateIds: { ...form.libraryStateIds },
    credentialSets: form.credentialSets.map((set) => ({ ...set })),
  };

  const upsertItem = (record: LibrarySourceRecord) => {
    const index = items.findIndex((item) => item.id === record.id);
    if (index >= 0)
      items = items.map((item, i) => (i === index ? record : item));
    else items = [...items, record];
  };

  const standardKeys: SourceLinkKey[] = [
    "advance_cte",
    ...(
      [
        "california",
        "colorado",
        "florida",
        "indiana",
        "ohio",
        "texas",
      ] as StateLinkKey[]
    ).filter((key) => next.states.includes(key)),
  ];

  for (const key of standardKeys) {
    const urls = urlsForKey(next, key);
    if (!urls.length) continue;
    const pinned: string[] = [...selectedIdsForKey(next, key)];
    for (const url of urls) {
      if (libraryItemsCoverUrl(next, items, key, url)) continue;
      const category = key === "advance_cte" ? "ADVANCE_CTE" : "STATE_STANDARD";
      const sourceKey = key === "advance_cte" ? "advance_cte" : key;
      const label = `Reading ${sourceLabel(key, url)}`;
      const record = await ensureOneUrl(
        {
          category,
          name: sourceLabel(key, url),
          source_key: sourceKey,
          url,
          cluster,
          pathway,
        },
        label,
        callOpts,
      );
      upsertItem(record);
      if (!pinned.includes(record.id)) pinned.push(record.id);
    }
    if (key === "advance_cte") {
      next.libraryAdvanceIds = pinned;
    } else {
      next.libraryStateIds = { ...next.libraryStateIds, [key]: pinned };
      if (!next.states.includes(key)) next.states = [...next.states, key];
    }
    next.sourceLinks[key] = "";
    next.urlLists = { ...next.urlLists, [key]: [] };
  }

  while (next.libraryCredentialIds.length < next.credentialSets.length) {
    next.libraryCredentialIds.push("");
  }
  for (let index = 0; index < next.credentialSets.length; index += 1) {
    const set = next.credentialSets[index];
    const blueprint = stripUrlQuotes(set.credentialBlueprint || "");
    if (!isHttpUrl(blueprint)) continue;
    if (next.libraryCredentialIds[index]) continue;
    const label = `Reading ${sourceLabel("advance_cte", blueprint)}`;
    const record = await ensureOneUrl(
      {
        category: "CERTIFICATE",
        name:
          set.targetCredentials.trim() ||
          set.foundationStandards.trim() ||
          sourceLabel("advance_cte", blueprint),
        source_key: "certificate",
        url: blueprint,
        cluster,
        pathway,
        foundation_standards: set.foundationStandards.trim() || null,
        target_credentials: set.targetCredentials.trim() || null,
        credential_blueprint: blueprint,
      },
      label,
      callOpts,
    );
    upsertItem(record);
    next.libraryCredentialIds[index] = record.id;
    next.credentialSets[index] = {
      foundationStandards: String(
        record.metadata?.foundation_standards || set.foundationStandards,
      ),
      targetCredentials: String(
        record.metadata?.target_credentials || set.targetCredentials,
      ),
      credentialBlueprint: String(
        record.metadata?.credential_blueprint || record.url || blueprint,
      ),
    };
  }

  return { form: next, libraryItems: items };
}
