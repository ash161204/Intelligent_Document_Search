import { useCallback, useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ApiError, api, messageOf, pageImage, type Manual } from "../api";
import { useSession } from "../App";

function ManualRow({ manual, onChanged, onDelete }: { manual: Manual; onChanged: (m: Manual) => void; onDelete: () => void }) {
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(manual.title);
  const [error, setError] = useState("");
  const ready = manual.status === "ready";

  async function save(e: FormEvent) {
    e.preventDefault();
    try {
      onChanged(await api.rename(manual.id, title));
      setEditing(false);
      setError("");
    } catch (err) {
      setError(messageOf(err));
    }
  }

  return (
    <li className="manual">
      <img src={pageImage(manual.id, 1)} alt="" loading="lazy" />
      <div className="manual-main">
        {editing ? (
          <form className="rename" onSubmit={save}>
            <input aria-label="Manual name" value={title} maxLength={200} required autoFocus onChange={(e) => setTitle(e.target.value)} />
            <button className="button">Save</button>
            <button type="button" className="link" onClick={() => setEditing(false)}>
              Cancel
            </button>
          </form>
        ) : (
          <h3>{ready ? <Link to={`/manuals/${manual.id}`}>{manual.title}</Link> : manual.title}</h3>
        )}
        <p className="muted">
          {manual.page_count} {manual.page_count === 1 ? "page" : "pages"}
          {manual.status === "processing" && <span className="working">Reading the manual…</span>}
        </p>
        {manual.sample && (
          <p className="muted credit">
            {manual.sample.source ? <a href={manual.sample.source}>{manual.sample.credit}</a> : manual.sample.credit}
          </p>
        )}
        {(error || manual.error) && <p className="error">{error || manual.error}</p>}
      </div>
      <div className="manual-actions">
        {!manual.sample && !editing && (
          <button
            className="link"
            aria-label={`Rename ${manual.title}`}
            onClick={() => {
              setTitle(manual.title);
              setEditing(true);
            }}
          >
            Rename
          </button>
        )}
        {!manual.sample && (
          <button className="link" aria-label={`Delete ${manual.title}`} onClick={onDelete}>
            Delete
          </button>
        )}
        {ready && (
          <Link className="button" to={`/manuals/${manual.id}`} aria-label={`Open ${manual.title}`}>
            Open
          </Link>
        )}
      </div>
    </li>
  );
}

export default function LibraryPage() {
  const { user, setUser } = useSession();
  const [manuals, setManuals] = useState<Manual[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [deleting, setDeleting] = useState<Manual | null>(null);
  const picker = useRef<HTMLInputElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);

  const refresh = useCallback(async () => {
    try {
      setManuals(await api.manuals());
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) setUser(null);
      else setError(messageOf(e));
    }
  }, [setUser]);

  useEffect(() => {
    document.title = "Your manuals · TechFix";
    refresh();
  }, [refresh]);

  const own = manuals?.filter((m) => !m.sample) ?? [];
  const samples = manuals?.filter((m) => m.sample) ?? [];
  const working = manuals?.some((m) => m.status === "processing") ?? false;
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(refresh, 1500);
    return () => clearInterval(timer);
  }, [working, refresh]);

  async function add(send: () => Promise<Manual>) {
    setBusy(true);
    setError("");
    try {
      const manual = await send();
      setManuals((list) => [manual, ...(list ?? [])]);
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  }

  function drop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files[0];
    if (file && !busy) add(() => api.upload(file));
  }

  async function confirmDelete() {
    if (!deleting) return;
    try {
      await api.remove(deleting.id);
      setManuals((list) => list?.filter((m) => m.id !== deleting.id) ?? null);
    } catch (e) {
      setError(messageOf(e));
    }
    dialog.current?.close();
  }

  return (
    <main className="library">
      <h1>Your manuals</h1>

      <section
        className={`drop ${dragging ? "dragging" : ""}`}
        aria-label="Add a manual"
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
      >
        <div>
          <h2>{busy ? "Uploading…" : "Add a manual"}</h2>
          <p className="muted">Drop a PDF here, up to 10 MB. Only you can see it{user?.email ? "." : ", and it's deleted after a day."}</p>
        </div>
        <div className="actions">
          <button className="button primary" disabled={busy} onClick={() => picker.current?.click()}>
            Choose PDF
          </button>
        </div>
        <input
          ref={picker}
          type="file"
          accept="application/pdf,.pdf"
          hidden
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) add(() => api.upload(file));
          }}
        />
      </section>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {manuals === null && !error && <p className="muted">Loading…</p>}
      {[own, samples].map(
        (group, i) =>
          group.length > 0 && (
            <section key={i} className="group" aria-label={i ? "Sample manuals" : "Your manuals"}>
              {i === 1 && <h2>{own.length ? "Sample manuals" : "Or start with a sample"}</h2>}
              <ul className="manuals" aria-live="polite">
                {group.map((m) => (
                  <ManualRow
                    key={m.id}
                    manual={m}
                    onChanged={(changed) => setManuals((list) => list?.map((x) => (x.id === changed.id ? changed : x)) ?? null)}
                    onDelete={() => {
                      setDeleting(m);
                      dialog.current?.showModal();
                    }}
                  />
                ))}
              </ul>
            </section>
          ),
      )}

      <dialog ref={dialog} aria-labelledby="delete-manual">
        <h2 id="delete-manual">Delete this manual?</h2>
        <p>“{deleting?.title}” and everything read from it will be deleted now.</p>
        <div className="actions">
          <button className="button" onClick={() => dialog.current?.close()}>
            Keep it
          </button>
          <button className="button danger" onClick={confirmDelete}>
            Delete manual
          </button>
        </div>
      </dialog>
    </main>
  );
}
