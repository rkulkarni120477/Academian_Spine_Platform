"use client";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <html lang="en">
      <body>
        <main id="main" style={{ padding: "1.5rem" }}>
          <section role="alert">
            <h1>The application failed to load</h1>
            <p>
              Reload the page or try again. If the problem continues, contact
              your administrator.
            </p>
            <button type="button" onClick={() => reset()}>
              Try again
            </button>
            <p>Reference: {error.digest ?? "none"}</p>
          </section>
        </main>
      </body>
    </html>
  );
}
