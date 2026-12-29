"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { ExportButtons } from "@/components/ExportButtons";
import { RequireAuth } from "@/components/RequireAuth";
import { SpineRowsEditor } from "@/components/SpineRowsEditor";
import { ValidationReport } from "@/components/ValidationReport";
import { GenerationPanel } from "@/components/GenerationPanel";
import { ErrorMessage, StatusBadge, describeError } from "@/components/ui";
import { spinesApi, type Auth } from "@/lib/api";
import type { RowFields } from "@/lib/contract";
import { canCloneVersion, canEditRows, canViewValidation, isWriter } from "@/lib/permissions";
import type { RowOut, SpineOut, ValidationOut, VersionOut } from "@/lib/types";

function SpineDetail({ spineId }: { spineId: string }) {
  const { token, tenant, me } = useAuth();
  const auth: Auth | null = token && tenant ? { token, tenant } : null;

  const [spine, setSpine] = useState<SpineOut | null>(null);
  const [versions, setVersions] = useState<VersionOut[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [rows, setRows] = useState<RowOut[]>([]);
  const [report, setReport] = useState<ValidationOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const selected = useMemo(
    () => versions.find((v) => v.id === selectedId) ?? null,
    [versions, selectedId],
  );

  const loadVersion = useCallback(
    async (a: Auth, versionId: string) => {
      const [nextRows, nextReport] = await Promise.all([
        spinesApi.rows(a, spineId, versionId),
        canViewValidation(me?.role)
          ? spinesApi.validation(a, spineId, versionId)
          : Promise.resolve(null),
      ]);
      setRows(nextRows);
      setReport(nextReport);
    },
    [spineId, me?.role],
  );

  const loadAll = useCallback(async () => {
    if (!auth) return;
    try {
      const [s, vs] = await Promise.all([
        spinesApi.get(auth, spineId),
        spinesApi.versions(auth, spineId),
      ]);
      setSpine(s);
      setVersions(vs);
      const newest = vs.reduce<VersionOut | null>(
        (best, v) => (best === null || v.version_number > best.version_number ? v : best),
        null,
      );
      const id = newest?.id ?? null;
      setSelectedId(id);
      if (id) await loadVersion(auth, id);
      setError(null);
    } catch (err) {
      setError(describeError(err));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [spineId, token, tenant, loadVersion]);

  useEffect(() => {
    // Data load: setState only runs after awaited requests resolve.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadAll();
  }, [loadAll]);

  async function selectVersion(versionId: string) {
    if (!auth) return;
    setSelectedId(versionId);
    setNotice(null);
    try {
      await loadVersion(auth, versionId);
    } catch (err) {
      setError(describeError(err));
    }
  }

  const handleGenerationFinished = useCallback(() => {
    setNotice("Generation finished. The new draft is listed under Versions.");
    void loadAll();
  }, [loadAll]);

  async function cloneSelected() {
    if (!auth || !selected) return;
    setError(null);
    try {
      const clone = await spinesApi.clone(auth, spineId, selected.id);
      setNotice(`Created draft version ${clone.version_number}.`);
      await loadAll();
      await selectVersion(clone.id);
    } catch (err) {
      setError(describeError(err));
    }
  }

  async function addRow(fields: Partial<RowFields>) {
    if (!auth || !selected) return;
    await spinesApi.addRow(auth, spineId, selected.id, fields);
    await loadVersion(auth, selected.id);
  }

  async function updateRow(row: RowOut, changes: Partial<RowFields>) {
    if (!auth || !selected) return;
    await spinesApi.updateRow(auth, spineId, selected.id, row.id, row.content_revision, changes);
    await loadVersion(auth, selected.id);
  }

  if (error && !spine) {
    return <ErrorMessage message={error} />;
  }
  if (!spine) {
    return <p role="status">Loading spine...</p>;
  }

  const editable = selected ? canEditRows(me?.role, selected.status) : false;

  return (
    <>
      <p>
        <Link href="/">Back to spines</Link>
      </p>
      <h1>{spine.title}</h1>
      <ErrorMessage message={error} />
      {notice ? <p role="status">{notice}</p> : null}

      <section aria-labelledby="versions-heading">
        <h2 id="versions-heading">Versions</h2>
        {versions.length === 0 ? <p>This spine has no versions.</p> : null}
        <div className="button-row">
          <label htmlFor="version-select">Selected version</label>
          <select
            id="version-select"
            value={selectedId ?? ""}
            onChange={(e) => selectVersion(e.target.value)}
            disabled={versions.length === 0}
          >
            {versions.map((v) => (
              <option key={v.id} value={v.id}>
                v{v.version_number} ({v.status})
              </option>
            ))}
          </select>
          {selected ? <StatusBadge status={selected.status} /> : null}
        </div>
        {selected ? (
          <div className="button-row">
            {canCloneVersion(me?.role) ? (
              <button type="button" className="secondary" onClick={cloneSelected}>
                Create new draft from v{selected.version_number}
              </button>
            ) : null}
            <Link href={`/reviews/${spineId}/${selected.id}`}>Open review and actions</Link>
          </div>
        ) : null}
      </section>

      {selected ? (
        <section aria-labelledby="rows-heading">
          <h2 id="rows-heading">Rows</h2>
          {!editable && isWriter(me?.role) ? (
            <p>This version is {selected.status}. Rows are read-only in this status.</p>
          ) : null}
          <SpineRowsEditor rows={rows} editable={editable} onAdd={addRow} onUpdate={updateRow} />
        </section>
      ) : null}

      {report ? <ValidationReport report={report} /> : null}

      {selected ? (
        <ExportButtons spineId={spineId} versionId={selected.id} status={selected.status} />
      ) : null}

      <GenerationPanel spineId={spineId} onFinished={handleGenerationFinished} />
    </>
  );
}

function SpineDetailRoute() {
  const params = useParams<{ spineId: string }>();
  return (
    <RequireAuth>
      <SpineDetail spineId={params.spineId} />
    </RequireAuth>
  );
}

export default function SpineDetailPage() {
  return (
    <Suspense fallback={<p role="status">Loading...</p>}>
      <SpineDetailRoute />
    </Suspense>
  );
}
