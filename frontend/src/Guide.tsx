import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, messageOf, type GuideMessage } from "./api";

/** Either a new problem to start on (nonce makes each start unique), or a saved conversation. */
export type GuideStart = { problem: string; nonce: number } | { chatId: string };

interface Props {
  manualId: string;
  start: GuideStart;
  onSaved: (chatId: string) => void;
  onPage: (page: number, scroll: boolean) => void;
}

export default function Guide({ manualId, start, onSaved, onPage }: Props) {
  const [messages, setMessages] = useState<GuideMessage[]>([]);
  const [chatId, setChatId] = useState("chatId" in start ? start.chatId : "");
  const [progress, setProgress] = useState("");
  const [error, setError] = useState("");
  const [failed, setFailed] = useState("");
  const [draft, setDraft] = useState("");
  const begun = useRef(false);

  async function send(text: string) {
    setDraft("");
    setError("");
    setFailed("");
    setProgress("Reading your message");
    setMessages((m) => [...m, { role: "user", text, kind: null, quick_replies: [], sources: [] }]);
    try {
      const reply = await api.guide(chatId ? `/chats/${chatId}/messages` : `/manuals/${manualId}/chats`, text, setProgress);
      setMessages((m) => [...m, reply.message]);
      setChatId(reply.chat_id);
      onSaved(reply.chat_id);
      if (reply.message.sources[0]) onPage(reply.message.sources[0].page, false);
    } catch (e) {
      setMessages((m) => m.slice(0, -1)); // a failed turn isn't saved, so don't show it as if it were
      setFailed(text);
      setError(messageOf(e));
    } finally {
      setProgress("");
    }
  }

  useEffect(() => {
    if (begun.current) return;
    begun.current = true;
    if ("chatId" in start) api.chat(start.chatId).then((c) => setMessages(c.messages), (e) => setError(messageOf(e)));
    else send(start.problem);
    // Runs once; the parent gives each start its own key.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const last = messages[messages.length - 1];
  const waiting = progress !== "";

  function submit(e: FormEvent) {
    e.preventDefault();
    if (draft.trim() && !waiting) send(draft.trim());
  }

  return (
    <section className="guide" aria-label="Guided help">
      <ol aria-live="polite">
        {messages.map((m, i) => (
          <li key={i} className={`turn ${m.role} ${m.kind ?? ""}`}>
            {m.kind === "technician" && <strong>Time for a technician</strong>}
            <p>{m.text}</p>
            {m.sources.length > 0 && (
              <p className="sources">
                <span className="muted">From the manual:</span>
                {[...new Set(m.sources.map((s) => s.page))].map((page) => (
                  <button key={page} className="cite" onClick={() => onPage(page, true)}>
                    Page {page}
                  </button>
                ))}
              </p>
            )}
          </li>
        ))}
        {waiting && <li className="turn progress">{progress}…</li>}
      </ol>

      {error && (
        <div className="guide-error" role="alert">
          <p className="error">{error}</p>
          {failed && (
            <button className="button" onClick={() => send(failed)}>
              Try again
            </button>
          )}
        </div>
      )}

      {!waiting && last?.role === "assistant" && (
        <>
          {last.quick_replies.length > 0 && (
            <div className="actions">
              {last.quick_replies.map((q) => (
                <button key={q} className="button" onClick={() => send(q)}>
                  {q}
                </button>
              ))}
            </div>
          )}
          <form className="reply" onSubmit={submit}>
            <input aria-label="Your reply" placeholder="Reply, or ask something else" value={draft} maxLength={300} onChange={(e) => setDraft(e.target.value)} />
            <button className="button">Send</button>
          </form>
          <small className="muted">Written by AI from this manual. Check the page before you act on it.</small>
        </>
      )}
    </section>
  );
}
