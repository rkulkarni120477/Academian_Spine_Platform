"use client";

import { useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { ErrorMessage, describeError } from "@/components/ui";
import { generationApi, libraryApi } from "@/lib/api";
import { canRequestGeneration } from "@/lib/permissions";
import type { GenerationJob, SourceOut } from "@/lib/types";

const POLL_INTERVAL_MS = 2000;
const MAX_POLLS = 60;
const TERMINAL: ReadonlySet<GenerationJob["status"]> = new Set(["SUCCEEDED", "FAILED"]);

const STATUS_TEXT: Record<GenerationJob["status"], string> = {
  QUEUED: "Queued. Waiting for the worker.",
  RUNNING: "Running. The draft is being generated.",
  SUCCEEDED: "Finished. A new draft version was created for human review.",
  FAILED: "Failed.",
};

/**
 * Requests an AI draft from a library source and polls the job until it ends.
 * The result is a DRAFT version. Approval and publication stay human actions.
 */
export function GenerationPanel({
  spineId,
  onFinished,
}: {
  spineId: string;
  onFinished: () => void;
}) {
  const { token, tenant, me } = useAuth();
  const allowed = canRequestGeneration(me?.role);
  const [sources, setSources] = useState<SourceOut[] | null>(null);
  const [sourceId, setSourceId] = useState("");
  const [job, setJob] = useState<GenerationJob | null>(null);
  const [polls, setPolls] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token || !tenant || !allowed) return;
    let cancelled = false;
    libraryApi
      .list({ token, tenant })
      .then((list) => {
        if (!cancelled) setSources(list);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(describeError(err));
      });
    return () => {
      cancelled = true;
    };
  }, [token, tenant, allowed]);

  useEffect(() => {
    if (!token || !tenant || !job || TERMINAL.has(job.status)) return;
    if (polls >= MAX_POLLS) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      generationApi
        .job({ token, tenant }, job.id)
        .then((next) => {
          if (cancelled) return;
          setJob(next);
          setPolls((n) => n + 1);
          if (next.status === "SUCCEEDED") onFinished();
        })
        .catch((err: unknown) => {
          if (!cancelled) setError(describeError(err));
        });
    }, POLL_INTERVAL_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [token, tenant, job, polls, onFinished]);

  if (!allowed) {
    return null;
  }

  async function start() {
    if (!token || !tenant || sourceId === "") return;
    setBusy(true);
    setError(null);
    setPolls(0);
    try {
      const created = await generationApi.request({ token, tenant }, spineId, sourceId);
      setJob(created);
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  const running = job !== null && !TERMINAL.has(job.status);
  const timedOut = running && polls >= MAX_POLLS;

  return (
    <section aria-labelledby="generation-heading" className="card">
      <h2 id="generation-heading">Generate with AI</h2>
      <p>
        Creates a draft from a library source. The draft is not approved or published; a human
        reviewer must do that.
      </p>
      <ErrorMessage message={error} />
      {sources === null && !error ? <p role="status">Loading library...</p> : null}
      {sources && sources.length === 0 ? (
        <p>Add a source to the library before generating a draft.</p>
      ) : null}
      {sources && sources.length > 0 ? (
        <div className="button-row">
          <label htmlFor="generation-source">Library source</label>
          <select
            id="generation-source"
            value={sourceId}
            onChange={(e) => setSourceId(e.target.value)}
            disabled={running || busy}
          >
            <option value="">Select a source</option>
            {sources.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>
          <button type="button" disabled={busy || running || sourceId === ""} onClick={start}>
            {busy ? "Requesting..." : "Generate draft"}
          </button>
        </div>
      ) : null}
      {job ? (
        <p role="status">
          {STATUS_TEXT[job.status]}
          {job.status === "FAILED" && job.error_code ? ` (${job.error_code})` : ""}
          {timedOut ? " Still running. Reload this page later to see the result." : ""}
        </p>
      ) : null}
    </section>
  );
}
