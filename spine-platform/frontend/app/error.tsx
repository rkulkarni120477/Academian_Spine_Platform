"use client";

import Link from "next/link";
import { useEffect } from "react";

export default function RouteError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // Log to the console only. Never send tokens or row content to external services.
    console.error(error.digest ?? error.name);
  }, [error]);

  return (
    <section role="alert">
      <h1>Something went wrong</h1>
      <p>
        The page could not be displayed. Your work on the server has not been
        changed by this error.
      </p>
      <div className="button-row">
        <button type="button" onClick={reset}>
          Try again
        </button>
        <Link href="/">Go to spines</Link>
      </div>
    </section>
  );
}
