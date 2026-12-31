"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";

import { useAuth } from "@/components/AuthProvider";

export function AppHeader() {
  const { status, me, tenantName, logout } = useAuth();
  const router = useRouter();

  async function handleLogout() {
    await logout();
    router.replace("/login");
  }

  return (
    <header className="app-header">
      <p className="brand">
        <Link href="/">Academian Spine Platform</Link>
      </p>
      {status === "authenticated" && me ? (
        <>
          <nav aria-label="Main">
            <ul className="nav-list">
              <li>
                <Link href="/">Spines</Link>
              </li>
              <li>
                <Link href="/reviews">Reviews</Link>
              </li>
              <li>
                <Link href="/library">Library</Link>
              </li>
            </ul>
          </nav>
          <div className="identity">
            <span>
              {me.name} ({me.role}, {tenantName})
            </span>
            <button type="button" onClick={handleLogout}>
              Log out
            </button>
          </div>
        </>
      ) : null}
    </header>
  );
}
