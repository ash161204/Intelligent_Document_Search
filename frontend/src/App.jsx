import { useEffect, useState } from "react";
import { api } from "./api.js";

// One search box. "smart" = hybrid ranking (keywords + meaning) with explanations: the default.
// The other modes are only exposed under "Advanced" for comparing ranking methods.
const MODES = [
  { id: "smart", label: "Smart: keywords + meaning (default)" },
  { id: "keyword", label: "Keywords only (BM25)" },
  { id: "semantic", label: "Meaning only (embeddings)" },
];
const LEGACY_MODES = { ask: "smart", hybrid: "smart" };

const EXAMPLES = [
  "Where can I find information about database design?",
  "vacation leave",
  "how do I take time off",
  "planning",
  "quantum physics",
];

function formatDate(iso) {
  return iso ? new Date(iso).toLocaleString() : "";
}

function Highlight({ text, terms }) {
  if (!terms?.length) return text;
  const escaped = terms.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const re = new RegExp(`\\b(${escaped.join("|")})\\w*`, "gi");
  const parts = [];
  let last = 0;
  for (const m of text.matchAll(re)) {
    parts.push(text.slice(last, m.index), <mark key={m.index}>{m[0]}</mark>);
    last = m.index + m[0].length;
  }
  parts.push(text.slice(last));
  return parts;
}

function AnswerText({ text, onCite }) {
  // Renders [n] as clickable citations and **bold** as <strong>; everything else stays plain text.
  return text.split(/(\[\d+\]|\*\*[^*]+\*\*)/g).map((part, i) => {
    const cite = part.match(/^\[(\d+)\]$/);
    if (cite) {
      return (
        <button key={i} type="button" className="cite" onClick={() => onCite(Number(cite[1]) - 1)}>
          {part}
        </button>
      );
    }
    if (/^\*\*[^*]+\*\*$/.test(part)) return <strong key={i}>{part.slice(2, -2)}</strong>;
    return part;
  });
}

function ResultCard({ result, rank, onOpen }) {
  return (
    <li className="result" id={`result-${rank}`}>
      <div className="result-head">
        <span className="rank">#{rank}</span>
        <button type="button" className="title-link" onClick={() => onOpen(result.id)}>
          {result.name}
        </button>
        <span className="chip">{result.category}</span>
        <span className={`chip quality ${result.match_quality}`}>{result.match_quality} match</span>
      </div>
      <p className="desc">{result.description}</p>
      {result.snippet && (
        <blockquote className="snippet">
          <Highlight text={result.snippet} terms={result.matched_terms} />
        </blockquote>
      )}
      <p className="reason">
        <strong>Why: </strong>
        {result.reason}
      </p>
      <div className="meta">
        <span className="bar" title={`relevance ${Math.round(result.relevance * 100)}%`}>
          <span style={{ width: `${Math.max(4, result.relevance * 100)}%` }} />
        </span>
        <span>score {result.score}</span>
        {result.bm25_rank != null && <span>keyword #{result.bm25_rank}</span>}
        {result.semantic_rank != null && <span>meaning #{result.semantic_rank}</span>}
        {result.semantic_score != null && <span>similarity {result.semantic_score.toFixed(2)}</span>}
      </div>
    </li>
  );
}

function DocumentPanel({ id, onClose }) {
  const [doc, setDoc] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    setDoc(null);
    setError(null);
    api.get(id).then(setDoc).catch((e) => setError(e.message));
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [id, onClose]);

  return (
    <div className="overlay" onClick={onClose}>
      <aside className="panel" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
        <button type="button" className="close" onClick={onClose} aria-label="Close">
          ×
        </button>
        {error && <p className="error">{error}</p>}
        {!doc && !error && <p className="muted">Loading…</p>}
        {doc && (
          <>
            <span className="chip">{doc.category}</span>
            <h2>{doc.name}</h2>
            <p className="desc">{doc.description}</p>
            <p className="muted small">
              Document #{doc.id} · created {formatDate(doc.created_at)} · updated {formatDate(doc.updated_at)}
            </p>
            <div className="content">{doc.content}</div>
          </>
        )}
      </aside>
    </div>
  );
}

export default function App() {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState("smart");
  const [category, setCategory] = useState("");
  const [rerank, setRerank] = useState(false);
  const [useLlm, setUseLlm] = useState(true);
  const [health, setHealth] = useState(null);
  const [categories, setCategories] = useState([]);
  const [allDocs, setAllDocs] = useState([]);
  const [response, setResponse] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);
  const [openId, setOpenId] = useState(null);

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth({ status: "down" }));
    api.categories().then(setCategories).catch(() => {});
    api.list().then((r) => setAllDocs(r.items)).catch((e) => setError(e.message));
    const params = new URLSearchParams(window.location.search);
    const q = params.get("q");
    const requested = LEGACY_MODES[params.get("mode")] ?? params.get("mode");
    const m = MODES.some((x) => x.id === requested) ? requested : "smart";
    if (q) {
      setQuery(q);
      setMode(m);
      run(q, m);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function run(q = query, m = mode) {
    const url = new URL(window.location.href);
    url.searchParams.set("q", q);
    url.searchParams.set("mode", m);
    window.history.replaceState(null, "", url);
    setError(null);
    setLoading(true);
    try {
      const result =
        m === "smart"
          ? // null = let the server decide (it uses the LLM whenever an API key is configured)
            await api.ask({ query: q, category, rerank, useLlm: useLlm ? null : false })
          : await api.search({ q, mode: m, category });
      setResponse(result);
    } catch (e) {
      setResponse(null);
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  function submit(e) {
    e.preventDefault();
    run();
  }

  function tryExample(q) {
    setQuery(q);
    run(q, mode);
  }

  const results = response?.results ?? [];
  const keywords = response?.interpreted_query?.keywords;

  return (
    <div className="page">
      <header className="top">
        <div>
          <h1>Document Search</h1>
          <p className="muted">Find company documents by keywords or by asking a question.</p>
        </div>
        {health && (
          <div className="status">
            <span className={health.status === "ok" ? "dot ok" : "dot bad"} />
            {health.status === "ok" ? `${health.documents} documents` : "API unavailable"}
            {health.semantic && <span className="chip">semantic: {health.semantic}</span>}
            {health.llm && <span className="chip">LLM on</span>}
          </div>
        )}
      </header>

      <form className="search" onSubmit={submit}>
        <div className="row">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Type keywords or ask a question, e.g. How do I get reimbursed for travel?"
            aria-label="Search query"
            maxLength={300}
            autoFocus
          />
          <select value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Category">
            <option value="">All categories</option>
            {categories.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
          <button type="submit" className="primary" disabled={loading || !query.trim()}>
            {loading ? "Searching…" : "Search"}
          </button>
        </div>
        <details className="advanced">
          <summary>Advanced options</summary>
          <div className="options">
            <label>
              Ranking:{" "}
              <select value={mode} onChange={(e) => setMode(e.target.value)} aria-label="Ranking method">
                {MODES.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </select>
            </label>
            {mode === "smart" && (
              <label>
                <input type="checkbox" checked={rerank} onChange={(e) => setRerank(e.target.checked)} /> Re-rank with
                cross-encoder
              </label>
            )}
            {mode === "smart" && health?.llm && (
              <label>
                <input type="checkbox" checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} /> AI answer
                with citations
              </label>
            )}
          </div>
        </details>
      </form>

      {error && <p className="error">{error}</p>}

      {response && (
        <section className="results-area">
          <div className="summary">
            {keywords && (
              <span>
                Searching for: <strong>{keywords.length ? keywords.join(", ") : "—"}</strong>
                {response.interpreted_query.rewritten_query && (
                  <> · rewritten as “{response.interpreted_query.rewritten_query}”</>
                )}
                {" · "}
              </span>
            )}
            <span>
              {response.total} result{response.total === 1 ? "" : "s"} ·{" "}
              {{ hybrid: "keywords + meaning", keyword: "keywords only", semantic: "meaning only" }[
                response.mode ?? response.interpreted_query?.mode
              ]}
            </span>
          </div>
          {response.notes?.map((n) => (
            <p key={n} className="note">
              {n}
            </p>
          ))}
          {response.answer && (
            <div className="answer">
              <h3>Answer</h3>
              <p>
                <AnswerText
                  text={response.answer}
                  onCite={(i) => document.getElementById(`result-${i + 1}`)?.scrollIntoView({ behavior: "smooth" })}
                />
              </p>
            </div>
          )}
          {results.length === 0 ? (
            <div className="empty">
              <p>{response.message || "No results."}</p>
            </div>
          ) : (
            <ol className="results">
              {results.map((r, i) => (
                <ResultCard key={r.id} result={r} rank={i + 1} onOpen={setOpenId} />
              ))}
            </ol>
          )}
        </section>
      )}

      {!response && !error && (
        <section className="browse">
          <h3>Try an example</h3>
          <div className="examples">
            {EXAMPLES.map((q) => (
              <button key={q} type="button" className="example" onClick={() => tryExample(q)}>
                {q}
              </button>
            ))}
          </div>
          <h3>All documents</h3>
          <ul className="doc-list">
            {allDocs.map((d) => (
              <li key={d.id}>
                <button type="button" className="title-link" onClick={() => setOpenId(d.id)}>
                  {d.name}
                </button>
                <span className="chip">{d.category}</span>
                <span className="muted small">{d.description}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {openId != null && <DocumentPanel id={openId} onClose={() => setOpenId(null)} />}
    </div>
  );
}
