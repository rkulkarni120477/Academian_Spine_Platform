"use client";

import { Suspense, useEffect, useState, type ReactNode } from "react";
import { useRouter, usePathname } from "next/navigation";
import { Menu, X } from "lucide-react";
import { useIdentity } from "@/providers/identity-provider";
import { Sidebar } from "@/components/sidebar";
import { PageSkeleton } from "@/components/page-skeletons";
import { cn } from "@/lib/utils";

export function AppShell({ children }: { children: ReactNode }) {
  const { isAuthenticated, isLoading } = useIdentity();
  const router = useRouter();
  const pathname = usePathname();
  // Off-canvas sidebar state for <md widths only; desktop ignores this
  // entirely (sidebar stays statically visible via md:static md:translate-x-0).
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      // trailingSlash is on and skipTrailingSlashRedirect disables the
      // auto-append, so the slash has to be explicit or the nav is a no-op.
      router.replace("/login/");
    }
  }, [isLoading, isAuthenticated, router]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- close the mobile drawer when the route changes
    setMobileNavOpen(false);
  }, [pathname]);

  // The drawer sits behind a backdrop, so it behaves as a modal: Escape has to
  // dismiss it, or keyboard users have no way out without a pointer.
  useEffect(() => {
    if (!mobileNavOpen) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setMobileNavOpen(false);
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [mobileNavOpen]);

  if (!isLoading && !isAuthenticated) {
    return null;
  }

  return (
    // overflow-hidden keeps the page itself from scrolling: without it the body
    // scrolls behind the h-dvh shell and you get a second scrollbar.
    <div className="flex h-dvh overflow-hidden bg-background">
      <button
        type="button"
        aria-label={mobileNavOpen ? "Close navigation" : "Open navigation"}
        aria-expanded={mobileNavOpen}
        aria-controls="app-sidebar"
        onClick={() => setMobileNavOpen((open) => !open)}
        className={cn(
          "fixed top-3 z-[45] flex h-9 w-9 items-center justify-center rounded-md border bg-card shadow-sm md:hidden",
          mobileNavOpen ? "left-[15.5rem]" : "left-3",
        )}
      >
        {mobileNavOpen ? (
          <X className="h-4 w-4" />
        ) : (
          <Menu className="h-4 w-4" />
        )}
      </button>
      {mobileNavOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/50 md:hidden"
          onClick={() => setMobileNavOpen(false)}
          aria-hidden="true"
        />
      )}
      <div
        id="app-sidebar"
        className={cn(
          // `invisible` (not just the off-screen transform) is what keeps the
          // closed drawer out of the tab order and the accessibility tree —
          // -translate-x-full alone leaves every nav link focusable off-screen.
          // Transitioning visibility defers the flip to the end of the slide,
          // so the close animation still plays. md: overrides both, since the
          // sidebar is permanently visible from that breakpoint up.
          "fixed inset-y-0 left-0 z-40 transition-[transform,visibility] duration-200 ease-in-out md:static md:visible md:translate-x-0",
          mobileNavOpen
            ? "visible translate-x-0"
            : "invisible -translate-x-full",
        )}
      >
        {/* Sidebar reads useSearchParams (to tell Spines from the Published
            filter), which needs a Suspense boundary under `output: 'export'`. */}
        <Suspense
          fallback={<div className="w-60 shrink-0 border-r bg-sidebar" />}
        >
          <Sidebar />
        </Suspense>
      </div>
      {/* tabIndex makes the scrollable region itself focusable, so keyboard
          users can scroll it directly (axe: scrollable-region-focusable) —
          without it, only individual focusable children inside can scroll it into view. */}
      <main
        className="flex-1 min-w-0 overflow-y-auto scrollbar-thin"
        tabIndex={0}
      >
        <div className="sticky top-0 z-20 h-14 border-b bg-card md:hidden" />
        {isLoading ? (
          <PageSkeleton data-testid="app-shell-loading" />
        ) : (
          children
        )}
      </main>
    </div>
  );
}
