import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { ApiError, api, messageOf, pageImage, type Manual, type PageResult } from "../api";
import { useSession } from "../App";
import Guide, { type GuideStart } from "../Guide";

const MATCH_LABEL = { strong: "Strong match", possible: "Possible match", weak: "Weak match" };

function Highlighted({ text, words }: { text: string; words: string[] }) {
  const useful = words.filter((w) => w.length > 2 || /\d/.test(w));
  if (!useful.length) return <>{text}</>;
  const escaped = useful.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const parts = text.split(new RegExp(`(?<![\\p{L}\\p{N}])((?:${escaped.join("|")})[\\p{L}\\p{N}]*)`, "giu"));
  return (
    <>
      {parts.map((part, i) => (i % 2 ? <mark key={i}>{part}</mark> : part))}
    </>
  );
}

export default function ManualPage() {
  const { id = "" } = useParams();
  const { setUser } = useSession();
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const [manual, setManual] = useState<Manual | null>(null);
  const [draft, setDraft] = useState(query);
  const [results, setResults] = useState<PageResult[] | null>(null);
  const savedChat = params.get("chat");
  const [guide, setGuide] = useState<GuideStart | null>(savedChat ? { chatId: savedChat } : null);
  const [canGuide, setCanGuide] = useState(false);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState("");
  const [loadedPage, setLoadedPage] = useState(0);
  const viewer = useRef<HTMLElement>(null);

  const count = manual?.page_count ?? 1;
  const page = Math.min(Math.max(Number(params.get("page")) || 1, 1), count);

  /** Starts from the real address, because two updates in a row would otherwise undo each other. */
  function setParam(name: string, value: string) {
    const next = new URLSearchParams(window.location.search);
    next.set(name, value);
    setParams(next, { replace: true });
  }

  function goTo(next: number, scroll = false) {
    setParam("page", String(next));
    // On a phone the page sits below the results.
    if (scroll && window.matchMedia("(max-width: 860px)").matches) viewer.current?.scrollIntoView({ behavior: "smooth" });
  }

  useEffect(() => {
    api.health().then((h) => setCanGuide(h.guided_help), () => {});
  }, []);

  useEffect(() => {
    api.manual(id).then(
      (m) => {
        setManual(m);
        document.title = `${m.title} · TechFix`;
      },
      (e) => (e instanceof ApiError && e.status === 401 ? setUser(null) : setError(messageOf(e))),
    );
  }, [id, setUser]);

  useEffect(() => {
    setDraft(query);
    setResults(null);
    if (!query) return;
    const stop = new AbortController();
    setSearching(true);
    setError("");
    (async () => {
      try {
        const found = (await api.search(id, query, stop.signal)).results;
        setResults(found);
        if (found[0] && !savedChat) goTo(found[0].page);
        setSearching(false);
      } catch (e) {
        if (stop.signal.aborted) return;
        setSearching(false);
        if (e instanceof ApiError && e.status === 401) setUser(null);
        else setError(messageOf(e));
      }
    })();
    return () => stop.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, query]);

  function ask(problem: string) {
    if (!problem) return;
    setParams({ q: problem });
    setGuide(canGuide ? { problem, nonce: Date.now() } : null);
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    ask(draft.trim());
  }

  if (!manual)
    return (
      <main className="center">
        {error ? <p role="alert">{error}</p> : <p className="muted">Loading…</p>}
        <Link to="/">Back to your manuals</Link>
      </main>
    );

  return (
    <main className="workspace">
      <section className="finder">
        <Link to="/" className="back">
          Your manuals
        </Link>
        <h1>{manual.title}</h1>
        <form className="ask" onSubmit={submit} role="search">
          <label htmlFor="problem">What's the problem?</label>
          <div>
            <input
              id="problem"
              value={draft}
              maxLength={300}
              autoFocus
              autoComplete="off"
              placeholder="For example: it won't drain"
              onChange={(e) => setDraft(e.target.value)}
            />
            <button className="button primary" disabled={searching}>
              {canGuide ? "Get help" : "Find page"}
            </button>
          </div>
        </form>
        {!query && manual.sample && (
          <div className="examples">
            <span className="muted">Try one:</span>
            {manual.sample.examples.map((example) => (
              <button key={example} className="button" onClick={() => ask(example)}>
                {example}
              </button>
            ))}
          </div>
        )}

        {guide && (
          <Guide
            key={"chatId" in guide ? guide.chatId : guide.nonce}
            manualId={id}
            start={guide}
            onPage={goTo}
            onSaved={(chat) => setParam("chat", chat)}
          />
        )}

        <div aria-live="polite">
          {searching && <p className="muted">Searching {count} pages…</p>}
          {error && <p className="error">{error}</p>}
          {results?.length === 0 && <p className="muted">Nothing in this manual matches. Try other words, or an error code.</p>}
          {results?.[0]?.match === "weak" && (
            <p className="note">This manual may not cover that. These are the closest pages.</p>
          )}
        </div>

        {guide && results && results.length > 0 && <h2>Closest pages</h2>}
        <ol className="hits">
          {results?.map((r) => (
            <li key={r.page}>
              <button className={`hit ${r.page === page ? "current" : ""}`} aria-current={r.page === page} onClick={() => goTo(r.page, true)}>
                <span className="page-tag" aria-label={`Page ${r.page}`}>
                  {r.page}
                </span>
                <span className="hit-body">
                  {r.heading && <strong>{r.heading}</strong>}
                  <span className="hit-text">
                    <Highlighted text={r.text} words={r.matched_words} />
                  </span>
                  <span className={`match ${r.match}`}>{MATCH_LABEL[r.match]}</span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      </section>

      <section className="viewer" ref={viewer} aria-label="Manual page">
        <div className="pager">
          <button className="button" disabled={page <= 1} onClick={() => goTo(page - 1)}>
            Previous
          </button>
          <span>
            Page <b>{page}</b> of {count}
          </span>
          <button className="button" disabled={page >= count} onClick={() => goTo(page + 1)}>
            Next
          </button>
        </div>
        <img
          className={loadedPage === page ? "" : "loading"}
          src={pageImage(id, page)}
          alt={`Page ${page} of ${manual.title}`}
          onLoad={() => setLoadedPage(page)}
        />
      </section>
    </main>
  );
}
