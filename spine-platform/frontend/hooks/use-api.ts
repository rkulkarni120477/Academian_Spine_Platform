"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api-client";
import { queryKeys } from "@/lib/query-keys";
import type {
  LibrarySourceListResponse,
  LibrarySourceRecord,
  ReviewListResponse,
  SpineListResponse,
  SpineResponse,
} from "@/types/api";

export function useSpines(
  filters: {
    limit?: number;
    offset?: number;
    status?: string;
    q?: string;
    cluster?: string;
    pathway?: string;
    sort?: "newest" | "oldest";
  },
  options?: { refetchInterval?: number | false },
) {
  return useQuery({
    queryKey: queryKeys.spines(filters),
    refetchOnMount: "always",
    refetchOnWindowFocus: true,
    refetchInterval: options?.refetchInterval,
    queryFn: () =>
      api.get<SpineListResponse>("/api/v1/spines", {
        limit: filters.limit ?? 20,
        offset: filters.offset ?? 0,
        status: filters.status,
        q: filters.q,
        cluster: filters.cluster,
        pathway: filters.pathway,
        sort: filters.sort,
      }),
  });
}

export function useSpine(spineId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.spine(spineId || ""),
    queryFn: () => api.get<SpineResponse>(`/api/v1/spines/${spineId}`),
    enabled: !!spineId,
  });
}

export function useAssignedReviews(enabled = true) {
  return useQuery({
    queryKey: queryKeys.assignedReviews,
    queryFn: () => api.get<ReviewListResponse>("/api/v1/reviews/assigned"),
    enabled,
  });
}

function libraryCrawlIsRunning(status: string | undefined): boolean {
  return status === "QUEUED" || status === "CRAWLING" || status === "PENDING";
}

export function useLibrarySources(filters: Record<string, unknown> = {}) {
  return useQuery({
    queryKey: queryKeys.librarySources(filters),
    queryFn: () =>
      api.get<LibrarySourceListResponse>("/api/v1/library", {
        limit: 200,
        ...filters,
      }),
    refetchInterval: (query) =>
      (query.state.data?.items ?? []).some((item) =>
        libraryCrawlIsRunning(item.crawl_status),
      )
        ? 3000
        : false,
  });
}

export function useRegisterLibrarySource() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api.post<LibrarySourceRecord>("/api/v1/library-sources", body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["library-sources"] }),
  });
}

export function useUploadLibrarySource() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (form: FormData) =>
      api.upload<LibrarySourceRecord>("/api/v1/library-sources/upload", form),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["library-sources"] }),
  });
}

export function useStartLibraryCrawl() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      sourceId,
      body,
    }: {
      sourceId: string;
      body: Record<string, string>;
    }) =>
      api.post<LibrarySourceRecord>(
        `/api/v1/library-sources/${sourceId}/crawl`,
        body,
      ),
    onSuccess: (_result, { sourceId }) => {
      qc.invalidateQueries({ queryKey: queryKeys.librarySource(sourceId) });
      qc.invalidateQueries({ queryKey: ["library-sources"] });
    },
  });
}

export function useDeleteLibrarySource() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sourceId: string) =>
      api.delete<void>(`/api/v1/library-sources/${sourceId}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["library-sources"] }),
  });
}
