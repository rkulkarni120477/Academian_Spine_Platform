"use client";

import { useEffect, useState, type FormEvent } from "react";

import { useAuth } from "@/components/AuthProvider";
import { RequireAuth } from "@/components/RequireAuth";
import { ErrorMessage, describeError } from "@/components/ui";
import { libraryApi, spinesApi, type Auth } from "@/lib/api";
import { canManageLibrary } from "@/lib/permissions";
import type { SourceOut, SpineOut } from "@/lib/types";

function LibraryView() {
  const { token, tenant, me } = useAuth();
  const auth: Auth | null = token && tenant ? { token, tenant } : null;
  const writer = canManageLibrary(me?.role);

  const [sources, setSources] = useState<SourceOut[] | null>(null);
  const [spines, setSpines] = useState<SpineOut[]>([]);
  const [spineId, setSpineId] = useState("");
  const [bound, setBound] = useState<SourceOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Bindings only apply to the spine they were loaded for, so an unselected spine shows none.
  const visibleBound = spineId ? bound : [];

  const [textTitle, setTextTitle] = useState("");
  const [textBody, setTextBody] = useState("");
  const [urlTitle, setUrlTitle] = useState("");
  const [urlValue, setUrlValue] = useState("");

  async function refresh(a: Auth) {
    const [list, spineList] = await Promise.all([libraryApi.list(a), spinesApi.list(a)]);
    setSources(list);
    setSpines(spineList);
  }

  useEffect(() => {
    if (!auth) return;
    let cancelled = false;
    // Data load: setState only runs after the awaited request resolves.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    refresh(auth).catch((err: unknown) => {
      if (!cancelled) setError(describeError(err));
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, tenant]);

  useEffect(() => {
    if (!auth || !spineId) {
      return;
    }
    let cancelled = false;
    libraryApi
      .boundTo(auth, spineId)
      .then((list) => {
        if (!cancelled) setBound(list);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(describeError(err));
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [spineId, token, tenant]);

  async function act(label: string, fn: (a: Auth) => Promise<unknown>) {
    if (!auth) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await fn(auth);
      setNotice(label);
      await refresh(auth);
      if (spineId) setBound(await libraryApi.boundTo(auth, spineId));
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  function addText(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void act("Text source added.", async (a) => {
      await libraryApi.addText(a, textTitle.trim(), textBody);
      setTextTitle("");
      setTextBody("");
    });
  }

  function addUrl(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void act("URL source added.", async (a) => {
      await libraryApi.addUrl(a, urlTitle.trim(), urlValue.trim());
      setUrlTitle("");
      setUrlValue("");
    });
  }

  return (
    <>
      <h1>Source library</h1>
      <p>Sources are private to this tenant. Bind them to a spine to use them as evidence.</p>
      <ErrorMessage message={error} />
      {notice ? <p role="status">{notice}</p> : null}

      {writer ? (
        <div className="form-grid">
          <form aria-labelledby="add-text-heading" onSubmit={addText} className="card">
            <h2 id="add-text-heading">Add text source</h2>
            <div className="field">
              <label htmlFor="text-title">Title</label>
              <input
                id="text-title"
                required
                maxLength={255}
                value={textTitle}
                onChange={(e) => setTextTitle(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="text-body">Content</label>
              <textarea
                id="text-body"
                required
                rows={6}
                maxLength={262144}
                value={textBody}
                onChange={(e) => setTextBody(e.target.value)}
              />
            </div>
            <button type="submit" disabled={busy || !textTitle.trim() || !textBody}>
              Add text source
            </button>
          </form>

          <form aria-labelledby="add-url-heading" onSubmit={addUrl} className="card">
            <h2 id="add-url-heading">Add URL source</h2>
            <div className="field">
              <label htmlFor="url-title">Title</label>
              <input
                id="url-title"
                required
                maxLength={255}
                value={urlTitle}
                onChange={(e) => setUrlTitle(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="url-value">URL</label>
              <input
                id="url-value"
                type="url"
                required
                minLength={8}
                maxLength={2048}
                value={urlValue}
                onChange={(e) => setUrlValue(e.target.value)}
              />
            </div>
            <button type="submit" disabled={busy || !urlTitle.trim() || !urlValue.trim()}>
              Add URL source
            </button>
          </form>
        </div>
      ) : (
        <p>Your role can view the library but cannot add sources.</p>
      )}

      <section aria-labelledby="sources-heading">
        <h2 id="sources-heading">Sources</h2>
        {sources === null && !error ? <p role="status">Loading library...</p> : null}
        {sources && sources.length === 0 ? <p>No sources yet.</p> : null}
        {sources && sources.length > 0 ? (
          <table>
            <caption className="sr-only">Library sources</caption>
            <thead>
              <tr>
                <th scope="col">Title</th>
                <th scope="col">Type</th>
                <th scope="col">Location</th>
              </tr>
            </thead>
            <tbody>
              {sources.map((s) => (
                <tr key={s.id}>
                  <td>{s.title}</td>
                  <td>{s.source_type}</td>
                  <td>{s.source_url ?? "Text"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
      </section>

      <section aria-labelledby="bind-heading" className="card">
        <h2 id="bind-heading">Bind sources to a spine</h2>
        <div className="field">
          <label htmlFor="bind-spine">Spine</label>
          <select id="bind-spine" value={spineId} onChange={(e) => setSpineId(e.target.value)}>
            <option value="">Choose a spine</option>
            {spines.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>
        </div>
        {spineId ? (
          <>
            <h3>Already bound</h3>
            {visibleBound.length === 0 ? <p>No sources bound to this spine.</p> : null}
            {visibleBound.length > 0 ? (
              <ul>
                {visibleBound.map((s) => (
                  <li key={s.id}>{s.title}</li>
                ))}
              </ul>
            ) : null}
            {writer && sources && sources.length > 0 ? (
              <>
                <h3>Bind a source</h3>
                <ul className="bind-list">
                  {sources.map((s) => (
                    <li key={s.id}>
                      {s.title}{" "}
                      <button
                        type="button"
                        className="secondary"
                        disabled={busy}
                        onClick={() =>
                          act(`Bound "${s.title}" to the spine.`, (a) =>
                            libraryApi.bind(a, spineId, s.id),
                          )
                        }
                      >
                        Bind<span className="sr-only"> {s.title}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            ) : null}
          </>
        ) : (
          <p>Choose a spine to see and manage its bound sources.</p>
        )}
      </section>
    </>
  );
}

export default function LibraryPage() {
  return (
    <RequireAuth>
      <LibraryView />
    </RequireAuth>
  );
}
