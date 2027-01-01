import { matchStaticExportFallback } from "@/lib/route-params";

const LOCAL_ORIGIN = "http://local";

function parseInternalHref(href: string): URL | null {
  if (!href.startsWith("/") || href.startsWith("//")) return null;
  try {
    return new URL(href, LOCAL_ORIGIN);
  } catch {
    return null;
  }
}

export function isRecoveredPath(href: string): boolean {
  const url = parseInternalHref(href);
  return !!url && matchStaticExportFallback(url.pathname) !== null;
}

export function recoveredHref(href: string): string {
  const url = parseInternalHref(href);
  if (!url) return href;
  const pathname = url.pathname.endsWith("/")
    ? url.pathname
    : `${url.pathname}/`;
  return `${pathname}${url.search}${url.hash}`;
}

export function navigateToRecoveredPath(
  href: string,
  mode: "push" | "replace" = "push",
): void {
  const target = recoveredHref(href);
  if (mode === "replace") window.history.replaceState(null, "", target);
  else window.history.pushState(null, "", target);
}
