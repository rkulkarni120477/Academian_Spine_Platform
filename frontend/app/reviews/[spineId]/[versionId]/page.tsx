"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState, type FormEvent } from "react";

import { useAuth } from "@/components/AuthProvider";
import { ExportButtons } from "@/components/ExportButtons";
import { RequireAuth } from "@/components/RequireAuth";
import { ValidationReport } from "@/components/ValidationReport";
import { ErrorMessage, NotYetAvailable, StatusBadge, describeError } from "@/components/ui";
import { directoryApi, spinesApi, type Auth } from "@/lib/api";
import {
  canApprove,
  canAssignSme,
  canPublish,
  canRequestChanges,
  canSubmitForReview,
  canViewValidation,
  isWriter,
} from "@/lib/permissions";
import type { AuditOut, DirectoryUser, ValidationOut, VersionOut } from "@/lib/types";

function ReviewDetail({ spineId, versionId }: { spineId: string; versionId: string }) {
  const { token, tenant, me } = useAuth();
  const auth: Auth | null = token && tenant ? { token, tenant } : null;
  const role = me?.role;

  const [version, setVersion] = useState<VersionOut | null>(null);
  const [report, setReport] = useState<ValidationOut | null>(null);
  const [audit, setAudit] = useState<AuditOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [smeId, setSmeId] = useState("");
  const [smeUsers, setSmeUsers] = useState<DirectoryUser[] | null>(null);
  const [smeLoadError, setSmeLoadError] = useState<string | null>(null);
  const [comment, setComment] = useState("");
  const [approveConfirmed, setApproveConfirmed] = useState(false);
  const [publishConfirmed, setPublishConfirmed] = useState(false);

  const load = useCallback(async () => {
    if (!auth) return;
    try {
      const versions = await spinesApi.versions(auth, spineId);
      const current = versions.find((v) => v.id === versionId) ?? null;
      setVersion(current);
      if (current) {
        const [events, validation] = await Promise.all([
          spinesApi.audit(auth, spineId, versionId),
          canViewValidation(role)
            ? spinesApi.validation(auth, spineId, versionId)
            : Promise.resolve(null),
        ]);
        setAudit(events);
        setReport(validation);
      }
      setError(current ? null : "Version not found in this spine.");
    } catch (err) {
      setError(describeError(err));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [spineId, versionId, token, tenant, role]);

  useEffect(() => {
    // Data load: setState only runs after awaited requests resolve.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  useEffect(() => {
    // The SME picker is shown only to writers; the directory endpoint serves them alone.
    if (!token || !tenant || !isWriter(role)) return;
    let cancelled = false;
    directoryApi
      .users({ token, tenant }, { role: "SME_REVIEWER" })
      .then((users) => {
        if (!cancelled) setSmeUsers(users);
      })
      .catch((err: unknown) => {
        if (!cancelled) setSmeLoadError(describeError(err));
      });
    return () => {
      cancelled = true;
    };
  }, [token, tenant, role]);

  /** Runs one server action. The server re-checks permissions; the UI only offers it. */
  async function run(label: string, action: (a: Auth) => Promise<VersionOut>) {
    if (!auth) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await action(auth);
      setVersion(updated);
      setNotice(`${label} succeeded. Version is now ${updated.status}.`);
      await load();
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  if (!version) {
    return error ? <ErrorMessage message={error} /> : <p role="status">Loading version...</p>;
  }

  const showAssign = canAssignSme(role, version.status);
  const showSubmit = canSubmitForReview(role, version.status);
  const showRequestChanges = canRequestChanges(role, version.status);
  const showApprove = canApprove(role, version.status);
  const showPublish = canPublish(role, version.status);
  const anyAction = showAssign || showSubmit || showRequestChanges || showApprove || showPublish;

  function onRequestChanges(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void run("Request changes", (a) =>
      spinesApi.requestChanges(a, spineId, versionId, comment.trim()),
    );
    setComment("");
  }

  return (
    <>
      <p>
        <Link href={`/spines/${spineId}`}>Back to spine</Link>
      </p>
      <h1>
        Review: version {version.version_number} <StatusBadge status={version.status} />
      </h1>
      <ErrorMessage message={error} />
      {notice ? <p role="status">{notice}</p> : null}

      {report ? <ValidationReport report={report} /> : null}

      <section aria-labelledby="actions-heading" className="card">
        <h2 id="actions-heading">Actions</h2>
        {!anyAction ? <p>No actions are available for your role in this status.</p> : null}

        {showAssign ? (
          <form
            aria-label="Assign SME reviewer"
            onSubmit={(e) => {
              e.preventDefault();
              void run("Assign SME", (a) => spinesApi.assignSme(a, spineId, versionId, smeId));
            }}
          >
            <h3>Assign SME reviewer</h3>
            <div className="field">
              <label htmlFor="sme-id">SME reviewer</label>
              <select
                id="sme-id"
                value={smeId}
                onChange={(e) => setSmeId(e.target.value)}
                disabled={!smeUsers || smeUsers.length === 0}
              >
                <option value="">Select an SME reviewer</option>
                {(smeUsers ?? []).map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.name} ({u.email})
                  </option>
                ))}
              </select>
              {smeLoadError ? <p className="error">{smeLoadError}</p> : null}
              {smeUsers && smeUsers.length === 0 ? (
                <p className="muted">No active SME reviewers exist in this tenant yet.</p>
              ) : null}
            </div>
            <button type="submit" disabled={busy || smeId === ""}>
              Assign reviewer
            </button>
          </form>
        ) : null}

        {showSubmit ? (
          <div>
            <h3>Submit for review</h3>
            <button
              type="button"
              disabled={busy}
              onClick={() => run("Submit", (a) => spinesApi.submit(a, spineId, versionId))}
            >
              Submit for review
            </button>
          </div>
        ) : null}

        {showRequestChanges ? (
          <form aria-label="Request changes" onSubmit={onRequestChanges}>
            <h3>Request changes</h3>
            <div className="field">
              <label htmlFor="changes-comment">Comment (1 to 2000 characters)</label>
              <textarea
                id="changes-comment"
                rows={4}
                maxLength={2000}
                required
                value={comment}
                onChange={(e) => setComment(e.target.value)}
              />
            </div>
            <button type="submit" disabled={busy || comment.trim() === ""}>
              Request changes
            </button>
          </form>
        ) : null}

        {showApprove ? (
          <div>
            <h3>Approve (human decision)</h3>
            <p>
              Approval is recorded under your name. Tick the box after you have reviewed every row.
            </p>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={approveConfirmed}
                onChange={(e) => setApproveConfirmed(e.target.checked)}
              />{" "}
              I have reviewed this version and approve it
            </label>
            <div>
              <button
                type="button"
                disabled={busy || !approveConfirmed}
                onClick={() => {
                  setApproveConfirmed(false);
                  void run("Approve", (a) => spinesApi.approve(a, spineId, versionId));
                }}
              >
                Approve version
              </button>
            </div>
          </div>
        ) : null}

        {showPublish ? (
          <div>
            <h3>Publish (human decision)</h3>
            <p>Publishing supersedes any earlier published version of this spine.</p>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={publishConfirmed}
                onChange={(e) => setPublishConfirmed(e.target.checked)}
              />{" "}
              I confirm this approved version should be published
            </label>
            <div>
              <button
                type="button"
                disabled={busy || !publishConfirmed}
                onClick={() => {
                  setPublishConfirmed(false);
                  void run("Publish", (a) => spinesApi.publish(a, spineId, versionId));
                }}
              >
                Publish version
              </button>
            </div>
          </div>
        ) : null}
      </section>

      <ExportButtons spineId={spineId} versionId={versionId} status={version.status} />

      <section aria-labelledby="audit-heading">
        <h2 id="audit-heading">Audit trail</h2>
        {audit.length === 0 ? <p>No audit events yet.</p> : null}
        {audit.length > 0 ? (
          <ol>
            {audit.map((event, i) => (
              <li key={`${event.created_at}-${i}`}>
                <strong>{event.action}</strong> by {event.actor} at {event.created_at}
                {event.detail ? `: ${event.detail}` : ""}
              </li>
            ))}
          </ol>
        ) : null}
      </section>

      <NotYetAvailable
        feature="AI-assisted review"
        reason="Agent review and enrichment are not in the backend yet. Human review is available above."
      />
    </>
  );
}

function ReviewDetailRoute() {
  const params = useParams<{ spineId: string; versionId: string }>();
  return (
    <RequireAuth>
      <ReviewDetail spineId={params.spineId} versionId={params.versionId} />
    </RequireAuth>
  );
}

export default function ReviewDetailPage() {
  return (
    <Suspense fallback={<p role="status">Loading...</p>}>
      <ReviewDetailRoute />
    </Suspense>
  );
}
