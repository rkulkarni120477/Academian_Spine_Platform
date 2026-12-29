"use client";

import { useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { ErrorMessage, describeError } from "@/components/ui";
import { downloadExport } from "@/lib/api";
import { canExport } from "@/lib/permissions";
import type { VersionStatus } from "@/lib/types";

export function ExportButtons({
  spineId,
  versionId,
  status,
}: {
  spineId: string;
  versionId: string;
  status: VersionStatus;
}) {
  const { token, tenant } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"csv" | "xlsx" | null>(null);
  const allowed = canExport(status);

  async function handleExport(format: "csv" | "xlsx") {
    if (!token || !tenant) return;
    setError(null);
    setBusy(format);
    try {
      const { blob, filename } = await downloadExport(spineId, versionId, format, {
        token,
        tenant,
      });
      const objectUrl = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = objectUrl;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(objectUrl);
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section aria-labelledby="export-heading" className="exports">
      <h3 id="export-heading">Export</h3>
      {allowed ? null : <p>Export is available only for approved or published versions.</p>}
      <div className="button-row">
        <button
          type="button"
          disabled={!allowed || busy !== null}
          onClick={() => handleExport("csv")}
        >
          {busy === "csv" ? "Preparing CSV..." : "Export CSV"}
        </button>
        <button
          type="button"
          disabled={!allowed || busy !== null}
          onClick={() => handleExport("xlsx")}
        >
          {busy === "xlsx" ? "Preparing XLSX..." : "Export XLSX"}
        </button>
      </div>
      <ErrorMessage message={error} />
    </section>
  );
}
