"use client";

import { useLayoutEffect, useState } from "react";
import { useParams, usePathname, useSearchParams } from "next/navigation";
import {
  readWindowPathname,
  catalogIdFromLocation,
  librarySourceIdFromLocation,
  reviewIdFromLocation,
  spineIdFromLocation,
  subscribeToBrowserLocation,
} from "@/lib/route-params";

export function useLocationPathname(): string {
  const nextPath = usePathname() || "";
  const [path, setPath] = useState(nextPath);

  useLayoutEffect(() => {
    return subscribeToBrowserLocation(() =>
      setPath(readWindowPathname(nextPath)),
    );
  }, [nextPath]);

  return path || nextPath;
}

export function useSpineId(): string {
  const params = useParams<{ spineId?: string }>();
  return spineIdFromLocation(useLocationPathname(), params?.spineId);
}

export function useCatalogId(): string {
  const params = useParams<{ catalogId?: string }>();
  return catalogIdFromLocation(useLocationPathname(), params?.catalogId);
}

export function useLibrarySourceId(): string {
  const params = useParams<{ sourceId?: string }>();
  return librarySourceIdFromLocation(useLocationPathname(), params?.sourceId);
}

export function useReviewId(): string {
  const params = useParams<{ reviewId?: string }>();
  return reviewIdFromLocation(useLocationPathname(), params?.reviewId);
}

export function useLocationSearchParam(name: string): string | undefined {
  const searchParams = useSearchParams();
  const fromNext = searchParams.get(name) || undefined;
  const [value, setValue] = useState(fromNext);

  useLayoutEffect(() => {
    const fromWindow = new URLSearchParams(window.location.search).get(name);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read window.location after hydration (static export)
    setValue(fromWindow || fromNext || undefined);
  }, [fromNext, name]);

  return value;
}
