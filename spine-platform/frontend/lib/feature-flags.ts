/**
 * Hidden on request (2026-09-29), not deleted.
 * Flip to true to restore the USMO registry, catalogs, spine concepts,
 * catalog crosswalk, the SME concept panel, and CRE Matrix export.
 * Backend routes stay mounted either way.
 */
export const SHOW_USMO_CATALOG_CROSSWALK = false;

/** Where a hidden USMO, catalog, or crosswalk URL should land. */
export function hiddenSectionRedirect(
  pathname: string,
  fallback = "/",
): string {
  const normalized = pathname.replace(/\/+$/, "") || "/";
  const spine = normalized.match(/\/spines\/([^/]+)\/crosswalk$/);
  const spineId = spine?.[1];
  if (spineId && spineId !== "_" && spineId !== "new") {
    return `/spines/${spineId}/`;
  }
  return fallback;
}
