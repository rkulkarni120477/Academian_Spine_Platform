"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { cn } from "@/lib/utils";
import { roleDisplayLabel, useIdentity } from "@/providers/identity-provider";
import { AcademianLogo } from "@/components/academian-logo";
import { SHOW_USMO_CATALOG_CROSSWALK } from "@/lib/feature-flags";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Skeleton } from "@/components/ui/skeleton";
import {
  LayoutDashboard,
  FileStack,
  PlusCircle,
  Eye,
  Globe,
  LogOut,
  Users,
  Shield,
  KeyRound,
  Activity,
  FolderOpen,
  Radar,
  BookMarked,
  Library,
  FileSpreadsheet,
} from "lucide-react";

type NavItem = {
  label: string;
  href: string;
  icon: typeof LayoutDashboard;
  roles?: Array<"CREATOR" | "SME_REVIEWER" | "ADMIN" | "VIEWER">;
  hidden?: boolean;
};

const ALL_NAV_ITEMS: NavItem[] = [
  { label: "Dashboard", href: "/", icon: LayoutDashboard },
  { label: "Spines", href: "/spines", icon: FileStack },
  {
    label: "Create Spine",
    href: "/spines/new",
    icon: PlusCircle,
    roles: ["CREATOR", "ADMIN"],
  },
  {
    label: "Source Library",
    href: "/library",
    icon: FolderOpen,
    roles: ["CREATOR", "ADMIN", "SME_REVIEWER"],
  },
  {
    label: "SME Reviews",
    href: "/reviews",
    icon: Eye,
    roles: ["SME_REVIEWER"],
  },
  {
    label: "Published",
    href: "/spines?status=PUBLISHED",
    icon: Globe,
  },
  {
    label: "Administration",
    href: "/admin/",
    icon: Users,
    roles: ["ADMIN"],
  },
  {
    label: "Roles",
    href: "/admin/roles",
    icon: Shield,
    roles: ["ADMIN"],
  },
  {
    label: "Permissions",
    href: "/admin/permissions",
    icon: KeyRound,
    roles: ["ADMIN"],
  },
  {
    label: "AI usage",
    href: "/admin/ai-usage",
    icon: Activity,
    roles: ["ADMIN"],
  },
  {
    label: "Observability",
    href: "/admin/observability",
    icon: Radar,
    roles: ["ADMIN"],
  },
  {
    label: "USMO registry",
    href: "/admin/usmo-registry",
    icon: BookMarked,
    roles: ["ADMIN"],
    hidden: !SHOW_USMO_CATALOG_CROSSWALK,
  },
  {
    label: "Catalogs",
    href: "/admin/catalogs",
    icon: Library,
    roles: ["ADMIN"],
    hidden: !SHOW_USMO_CATALOG_CROSSWALK,
  },
  {
    label: "Input Generator",
    href: "/admin/input-generator",
    icon: FileSpreadsheet,
    roles: ["ADMIN"],
  },
];

/**
 * Only pages ported to the target are shown. Restore an entry here when its page is ported
 * (Dashboard, Create Spine, the admin pages, and USMO/Catalogs are not ported yet).
 */
const PORTED_NAV_HREFS = new Set([
  "/spines",
  "/library",
  "/reviews",
  "/spines?status=PUBLISHED",
  "/admin/",
]);
const NAV_ITEMS: NavItem[] = ALL_NAV_ITEMS.filter((item) =>
  PORTED_NAV_HREFS.has(item.href),
);

/** Path without its trailing slash, so `/spines/` and `/spines` compare equal. */
function normalizePath(value: string): string {
  return value.replace(/\/+$/, "") || "/";
}

/**
 * Resolve the single active nav entry.
 *
 * Plain prefix matching lit up three entries at once on `/spines/new`: "Spines"
 * and "Published" both sit on `/spines`, and "Create Spine" is nested under it.
 * Rules: a query-scoped entry (Published) wins only on an exact filter match,
 * otherwise the entry with the longest matching path wins.
 */
function resolveActiveHref(
  items: NavItem[],
  pathname: string,
  status: string | null,
): string | null {
  const path = normalizePath(pathname);

  for (const item of items) {
    const [base, query] = item.href.split("?");
    if (!query) continue;
    const expected = new URLSearchParams(query).get("status");
    if (normalizePath(base) === path && status === expected) return item.href;
  }

  let best: NavItem | null = null;
  let bestLength = -1;
  for (const item of items) {
    if (item.href.includes("?")) continue;
    const base = normalizePath(item.href);
    const matches =
      base === "/"
        ? path === "/"
        : path === base || path.startsWith(`${base}/`);
    if (matches && base.length > bestLength) {
      best = item;
      bestLength = base.length;
    }
  }
  return best?.href ?? null;
}

export function Sidebar() {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const activeHref = resolveActiveHref(
    NAV_ITEMS,
    pathname,
    searchParams.get("status"),
  );
  const router = useRouter();
  const { me, role, roles, logout, isLoading } = useIdentity();

  const initials =
    me?.name
      ?.split(" ")
      .map((n) => n[0])
      .join("")
      .slice(0, 2)
      .toUpperCase() || "?";

  async function onSignOut() {
    await logout();
    // Hard navigation, not router.replace: the login page bounces authenticated
    // users back to "/", and a client-side nav races that check against the
    // identity state still unwinding. A full load also drops the query cache,
    // so nothing refetches into the revoked session.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- hard navigation on sign-out is deliberate (see comment above)
    window.location.href = "/";
  }

  return (
    <aside className="flex h-dvh w-60 flex-col border-r bg-sidebar shrink-0">
      <div className="flex items-center gap-2.5 px-5 h-16 border-b">
        <button
          type="button"
          aria-label="Go to dashboard"
          title="Go to dashboard"
          onClick={() => router.push("/")}
          className="flex h-9 w-9 items-center justify-center rounded-lg transition-opacity hover:opacity-90"
        >
          <AcademianLogo className="h-8 w-8" />
        </button>
        <div>
          <p className="text-sm font-bold text-foreground leading-tight">
            Academian
          </p>
          <p className="text-[11px] text-muted-foreground leading-tight">
            Career Spine Builder
          </p>
        </div>
      </div>

      <nav
        className="flex-1 px-3 py-4 space-y-0.5 overflow-y-auto"
        aria-busy={isLoading || undefined}
      >
        {isLoading
          ? Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="flex items-center gap-3 px-3 py-2">
                <Skeleton className="h-4 w-4 shrink-0" />
                <Skeleton className="h-5 w-28" />
              </div>
            ))
          : NAV_ITEMS.filter(
              (item) =>
                !item.hidden &&
                (!item.roles ||
                  item.roles.some((r) => roles.includes(r)) ||
                  (roles.includes("SUPER_ADMIN") &&
                    item.roles.includes("ADMIN"))),
            ).map((item) => {
              const Icon = item.icon;
              const active = item.href === activeHref;
              return (
                <Link
                  key={item.label}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "flex w-full items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                    active
                      ? "bg-primary/10 text-primary"
                      : "text-muted-foreground hover:bg-muted hover:text-foreground",
                  )}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  {item.label}
                </Link>
              );
            })}
      </nav>

      {isLoading ? (
        <div
          className="border-t p-3 space-y-2"
          data-testid="sidebar-user-loading"
        >
          <div className="flex items-center gap-3 px-2 py-2">
            <Skeleton className="h-9 w-9 shrink-0 rounded-full" />
            <div className="flex-1 space-y-1">
              <Skeleton className="h-5 w-24" />
              <Skeleton className="h-4 w-16" />
            </div>
          </div>
          <div className="px-3 py-2">
            <Skeleton className="h-5 w-32" />
          </div>
          <div className="px-3 py-2">
            <Skeleton className="h-5 w-20" />
          </div>
        </div>
      ) : (
        <div className="border-t p-3 space-y-2">
          <div className="flex items-center gap-3 rounded-md px-2 py-2 hover:bg-muted cursor-pointer transition-colors">
            <Avatar className="h-9 w-9">
              <AvatarFallback className="bg-primary/10 text-primary text-xs font-semibold">
                {initials}
              </AvatarFallback>
            </Avatar>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-foreground truncate">
                {me?.name || "Unknown"}
              </p>
              <p className="text-xs text-muted-foreground truncate">
                {roleDisplayLabel(
                  roles.includes("SUPER_ADMIN") ? "SUPER_ADMIN" : me?.role,
                )}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => void onSignOut()}
            className="flex w-full items-center gap-2 rounded-md bg-transparent px-3 py-2 text-sm text-muted-foreground hover:bg-muted hover:text-foreground"
            data-testid="sign-out"
          >
            <LogOut className="h-4 w-4" />
            Sign out
          </button>
        </div>
      )}
    </aside>
  );
}
