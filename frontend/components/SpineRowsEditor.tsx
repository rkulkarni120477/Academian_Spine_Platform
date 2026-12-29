"use client";

import { useState, type FormEvent } from "react";

import { ErrorMessage, describeError } from "@/components/ui";
import { CSV_HEADER, REQUIRED_FIELDS, emptyRowFields, type RowFields } from "@/lib/contract";
import type { RowOut } from "@/lib/types";

export interface RowsEditorProps {
  rows: RowOut[];
  editable: boolean;
  onAdd: (fields: Partial<RowFields>) => Promise<void>;
  onUpdate: (row: RowOut, changes: Partial<RowFields>) => Promise<void>;
}

/** Shared field inputs for add and edit. Fields keep the exact 14-column order. */
function RowFieldInputs({
  idPrefix,
  values,
  onChange,
}: {
  idPrefix: string;
  values: RowFields;
  onChange: (name: keyof RowFields, value: string) => void;
}) {
  return (
    <>
      {CSV_HEADER.map((name) => {
        const id = `${idPrefix}-${name.replace(/[^A-Za-z0-9_-]/g, "_")}`;
        const required = REQUIRED_FIELDS.includes(name);
        return (
          <div className="field" key={name}>
            <label htmlFor={id}>
              {name}
              {required ? " (required)" : ""}
            </label>
            <input
              id={id}
              type="text"
              value={values[name]}
              required={required}
              onChange={(e) => onChange(name, e.target.value)}
            />
          </div>
        );
      })}
    </>
  );
}

function pickChanges(original: RowOut, values: RowFields): Partial<RowFields> {
  const changes: Partial<RowFields> = {};
  for (const name of CSV_HEADER) {
    const before = original.fields[name] ?? "";
    if (values[name] !== before) {
      changes[name] = values[name];
    }
  }
  return changes;
}

export function SpineRowsEditor({ rows, editable, onAdd, onUpdate }: RowsEditorProps) {
  const [adding, setAdding] = useState(false);
  const [draft, setDraft] = useState<RowFields>(emptyRowFields);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editValues, setEditValues] = useState<RowFields>(emptyRowFields);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submitAdd(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await onAdd(draft);
      setDraft(emptyRowFields());
      setAdding(false);
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  function startEdit(row: RowOut) {
    setError(null);
    setEditingId(row.id);
    const values = emptyRowFields();
    for (const name of CSV_HEADER) {
      values[name] = row.fields[name] ?? "";
    }
    setEditValues(values);
  }

  async function submitEdit(event: FormEvent<HTMLFormElement>, row: RowOut) {
    event.preventDefault();
    setError(null);
    const changes = pickChanges(row, editValues);
    if (Object.keys(changes).length === 0) {
      setEditingId(null);
      return;
    }
    setBusy(true);
    try {
      await onUpdate(row, changes);
      setEditingId(null);
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  if (rows.length === 0 && !editable) {
    return <p>This version has no rows.</p>;
  }

  return (
    <div className="rows">
      <ErrorMessage message={error} />
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Spine rows">
        <table>
          <caption className="sr-only">Spine rows, 14 national columns</caption>
          <thead>
            <tr>
              <th scope="col">#</th>
              {CSV_HEADER.map((name) => (
                <th scope="col" key={name}>
                  {name}
                </th>
              ))}
              {editable ? <th scope="col">Actions</th> : null}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) =>
              editingId === row.id ? (
                <tr key={row.id}>
                  <td colSpan={CSV_HEADER.length + (editable ? 2 : 1)}>
                    <form
                      onSubmit={(e) => submitEdit(e, row)}
                      aria-label={`Edit row ${row.position}`}
                    >
                      <div className="form-grid">
                        <RowFieldInputs
                          idPrefix={`edit-${row.id}`}
                          values={editValues}
                          onChange={(name, value) =>
                            setEditValues((prev) => ({ ...prev, [name]: value }))
                          }
                        />
                      </div>
                      <button type="submit" disabled={busy}>
                        Save row
                      </button>{" "}
                      <button type="button" onClick={() => setEditingId(null)} disabled={busy}>
                        Cancel
                      </button>
                    </form>
                  </td>
                </tr>
              ) : (
                <tr key={row.id}>
                  <th scope="row">{row.position}</th>
                  {CSV_HEADER.map((name) => (
                    <td key={name}>{row.fields[name] ?? ""}</td>
                  ))}
                  {editable ? (
                    <td>
                      <button type="button" onClick={() => startEdit(row)}>
                        Edit<span className="sr-only"> row {row.position}</span>
                      </button>
                    </td>
                  ) : null}
                </tr>
              ),
            )}
          </tbody>
        </table>
      </div>

      {editable ? (
        adding ? (
          <form onSubmit={submitAdd} aria-label="Add row" className="add-row">
            <h3>Add row</h3>
            <div className="form-grid">
              <RowFieldInputs
                idPrefix="add-row"
                values={draft}
                onChange={(name, value) => setDraft((prev) => ({ ...prev, [name]: value }))}
              />
            </div>
            <button type="submit" disabled={busy}>
              Add row
            </button>{" "}
            <button type="button" onClick={() => setAdding(false)} disabled={busy}>
              Cancel
            </button>
          </form>
        ) : (
          <button type="button" onClick={() => setAdding(true)}>
            Add row
          </button>
        )
      ) : null}
    </div>
  );
}
