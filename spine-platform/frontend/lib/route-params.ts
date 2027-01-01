const PLACEHOLDER = "_";
const STATIC_SPINE_SEGMENTS = new Set(["new"]);

export type SpineFallbackSection =
  | "detail"
  | "generate"
  | "editor"
  | "published"
  | "sources"
  | "crosswalk"
  | "crawl";

export type StaticExportFallbackMatch =
  | { kind: "spine"; spineId: string; section: SpineFallbackSection }
  | { kind: "review"; reviewId: string }
  | { kind: "catalog"; catalogId: string }
  | { kind: "library"; sourceId: string };

function bakedValue(param: string | string[] | undefined): string {
  if (Array.isArray(param)) return param[0] || "";
  return param || "";
}

function normalizePathname(pathname: string): string {
  if (!pathname || pathname === "/") return "/";
  return pathname.replace(/\/+$/, "") || "/";
}

export function spineIdFromLocation(
  pathname: string,
  param: string | string[] | undefined,
): string {
  const baked = bakedValue(param);
  if (baked && baked !== PLACEHOLDER) return baked;
  const match = pathname.match(/\/spines\/([^/]+)/);
  const fromPath = match?.[1] || "";
  if (fromPath && fromPath !== PLACEHOLDER && fromPath !== "new")
    return fromPath;
  return baked;
}

export function catalogIdFromLocation(
  pathname: string,
  param: string | string[] | undefined,
): string {
  const baked = bakedValue(param);
  if (baked && baked !== PLACEHOLDER) return baked;
  const match = pathname.match(/\/admin\/catalogs\/([^/]+)/);
  const fromPath = match?.[1] || "";
  if (fromPath && fromPath !== PLACEHOLDER) return fromPath;
  return baked;
}

export function librarySourceIdFromLocation(
  pathname: string,
  param: string | string[] | undefined,
): string {
  const baked = bakedValue(param);
  if (baked && baked !== PLACEHOLDER) return baked;
  const match = pathname.match(/\/library\/([^/]+)/);
  const fromPath = match?.[1] || "";
  if (fromPath && fromPath !== PLACEHOLDER) return fromPath;
  return baked;
}

export function reviewIdFromLocation(
  pathname: string,
  param: string | string[] | undefined,
): string {
  const baked = bakedValue(param);
  if (baked && baked !== PLACEHOLDER) return baked;
  const match = pathname.match(/\/reviews\/([^/]+)/);
  const fromPath = match?.[1] || "";
  if (fromPath && fromPath !== PLACEHOLDER) return fromPath;
  return baked;
}

export function matchStaticExportFallback(
  pathname: string,
): StaticExportFallbackMatch | null {
  const trimmed = normalizePathname(pathname);
  const spine = trimmed.match(
    /^\/spines\/([^/]+)(?:\/(generate|editor|published|sources|crosswalk|crawl))?$/,
  );
  if (spine) {
    const spineId = spine[1];
    if (!spineId || STATIC_SPINE_SEGMENTS.has(spineId)) return null;
    const section = (spine[2] as SpineFallbackSection | undefined) || "detail";
    return { kind: "spine", spineId, section };
  }
  const review = trimmed.match(/^\/reviews\/([^/]+)$/);
  if (review?.[1]) {
    return { kind: "review", reviewId: review[1] };
  }
  const catalog = trimmed.match(/^\/admin\/catalogs\/([^/]+)$/);
  if (catalog?.[1] && catalog[1] !== PLACEHOLDER) {
    return { kind: "catalog", catalogId: catalog[1] };
  }
  const library = trimmed.match(/^\/library\/([^/]+)$/);
  if (library?.[1] && library[1] !== PLACEHOLDER) {
    return { kind: "library", sourceId: library[1] };
  }
  return null;
}

export function shouldRecoverStaticExportRoute(
  pathname: string,
  params: {
    spineId?: string | string[];
    reviewId?: string | string[];
    catalogId?: string | string[];
    sourceId?: string | string[];
  },
): boolean {
  const match = matchStaticExportFallback(pathname);
  if (!match) return false;
  if (match.kind === "spine") {
    const baked = bakedValue(params.spineId);
    return baked !== match.spineId && baked !== PLACEHOLDER;
  }
  if (match.kind === "catalog") {
    const baked = bakedValue(params.catalogId);
    return baked !== match.catalogId && baked !== PLACEHOLDER;
  }
  if (match.kind === "library") {
    const baked = bakedValue(params.sourceId);
    return baked !== match.sourceId && baked !== PLACEHOLDER;
  }
  const baked = bakedValue(params.reviewId);
  return baked !== match.reviewId && baked !== PLACEHOLDER;
}

export function readWindowPathname(fallback: string): string {
  if (typeof window === "undefined") return fallback;
  const path = window.location.pathname;
  if (
    /\/(spines|reviews)\//.test(path) ||
    /\/admin\/catalogs\/[^/]+/.test(path) ||
    /\/library\/[^/]+/.test(path)
  )
    return path;
  return fallback || path;
}

const locationListeners = new Set<() => void>();
let historyPatched = false;
let originalPushState: History["pushState"] | undefined;
let originalReplaceState: History["replaceState"] | undefined;
let notifyScheduled = false;

function nativePushState(): History["pushState"] {
  return History.prototype.pushState.bind(window.history);
}

function nativeReplaceState(): History["replaceState"] {
  return History.prototype.replaceState.bind(window.history);
}

/**
 * Marker kept on `window.history` rather than in a module variable.
 *
 * Fast Refresh re-evaluates this module while the previous patch is still
 * installed on `window.history`. A module-level "already patched" flag resets
 * on re-evaluation, so the new patch would capture the *old patch* as its
 * "original" and call it — recursing until "Maximum call stack size exceeded".
 * The history object survives re-evaluation, so the flag has to live there.
 */

function notifyLocationListeners() {
  locationListeners.forEach((listener) => listener());
}

function scheduleLocationNotify() {
  if (notifyScheduled) return;
  notifyScheduled = true;
  queueMicrotask(() => {
    notifyScheduled = false;
    notifyLocationListeners();
  });
}

export function subscribeToBrowserLocation(onChange: () => void): () => void {
  locationListeners.add(onChange);
  onChange();
  if (typeof window !== "undefined" && !historyPatched) {
    historyPatched = true;
    originalPushState = nativePushState();
    originalReplaceState = nativeReplaceState();
    window.history.pushState = (...args: Parameters<History["pushState"]>) => {
      originalPushState?.(...args);
      scheduleLocationNotify();
    };
    window.history.replaceState = (
      ...args: Parameters<History["replaceState"]>
    ) => {
      originalReplaceState?.(...args);
      scheduleLocationNotify();
    };
    window.addEventListener("popstate", notifyLocationListeners);
  }

  // The patch is deliberately never removed: restoring a saved reference risks
  // reinstating an older patched function. With no listeners it is a no-op.
  return () => {
    locationListeners.delete(onChange);
  };
}
