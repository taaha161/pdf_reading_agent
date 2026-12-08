import { useEffect, useRef, useState } from "react";
import { exportTransactions, sendChatMessage } from "../api/client";
import { FREE_SIGNUP_PAGES } from "../lib/pricing";
import { trackEvent } from "../lib/analytics";
import { ReplyTable, ReplyText } from "./ChatReply";
import "./ChatPanel.css";

const SUGGESTIONS = [
  "Show all money received",
  "List every ATM withdrawal",
  "Which categories did I spend the most on?",
  "Give me all transactions from Amazon",
];

// Earlier turns sent with each question so follow-ups ("download those") work.
const HISTORY_TURNS = 6;

function SparkIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z" />
      <path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z" />
    </svg>
  );
}

function SendIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M5 12h14" />
      <path d="m13 6 6 6-6 6" />
    </svg>
  );
}

function TableIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <path d="M3 10h18M9 4v16" />
    </svg>
  );
}

function ChatDownload({ transactions }) {
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const download = async (format) => {
    setBusy(format);
    setError(null);
    try {
      await exportTransactions(transactions, { format, filenameBase: "chat-transactions", includeTotals: true });
    } catch (e) {
      setError(e.message || "Failed to download file");
    } finally {
      setBusy(null);
    }
  };
  const count = transactions.length;
  const groupCount = new Set(transactions.map((t) => t.group).filter(Boolean)).size;
  return (
    <div className="chat-download">
      <span className="chat-download-icon"><TableIcon /></span>
      <span className="chat-download-label">
        <strong>{count} transaction{count === 1 ? "" : "s"}</strong>
        <span>{groupCount > 0 ? `in ${groupCount} sub-categor${groupCount === 1 ? "y" : "ies"}, ` : ""}ready to download</span>
      </span>
      <div className="chat-download-actions">
        <button type="button" onClick={() => download("xlsx")} disabled={!!busy}>
          {busy === "xlsx" ? "Downloading…" : "Excel"}
        </button>
        <button type="button" onClick={() => download("csv")} disabled={!!busy}>
          {busy === "csv" ? "Downloading…" : "CSV"}
        </button>
      </div>
      {error && <span className="chat-download-error">{error}</span>}
    </div>
  );
}

/** onAnswerRows(rows): called with the rows the latest answer attached ([] when none), so the page can highlight them. */
export default function ChatPanel({ jobId, disabled, requireLogin, onRequireLogin, hideHeading, onAnswerRows }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  // Guest tried to ask: explain the account requirement here instead of leaving the page.
  const [gated, setGated] = useState(false);
  const listRef = useRef(null);

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, loading]);

  const send = async (preset) => {
    if (requireLogin) {
      setGated(true);
      return;
    }
    const text = (preset ?? input).trim();
    if (!text || !jobId || disabled || loading) return;
    setInput("");
    const history = messages.slice(-HISTORY_TURNS).map(({ role, content }) => ({ role, content }));
    setMessages((m) => [...m, { role: "user", content: text }]);
    setLoading(true);
    setError(null);
    try {
      const { reply, transactions } = await sendChatMessage(jobId, text, history);
      setMessages((m) => [...m, { role: "assistant", content: reply, transactions }]);
      onAnswerRows?.(transactions || [], text);
      trackEvent("ai_query", { rows: (transactions || []).length }); // never the question text
    } catch (e) {
      setError(e.message || "Failed to get reply");
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="chat-panel" data-clarity-mask="true">
      {!hideHeading && (
        <header className="chat-head">
          <span className="chat-head-icon"><SparkIcon /></span>
          <div>
            <h2>Ask your statement</h2>
            <p className="chat-hint">Find, total and export any transactions in plain English.</p>
          </div>
        </header>
      )}
      <div className="messages" ref={listRef}>
        {messages.length === 0 && (
          <div className="chat-empty">
            <p className="chat-empty-title">Ask anything about this statement</p>
            <p className="chat-empty-body">
              Pull out the transactions you need, like &ldquo;Give me all transactions from John&rdquo;,
              then download them as Excel or CSV.
            </p>
            <div className="chat-suggestions">
              {SUGGESTIONS.map((s) => (
                <button key={s} type="button" onClick={() => send(s)} disabled={disabled || loading}>
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((msg, i) => (
          <div key={i} className={`message ${msg.role}`}>
            {msg.role === "assistant" && <span className="message-avatar"><SparkIcon /></span>}
            <div className={`message-bubble${msg.transactions?.length > 0 ? " message-bubble--wide" : ""}`}>
              {msg.role === "assistant"
                ? <ReplyText text={msg.content} />
                : <div className="message-content">{msg.content}</div>}
              {msg.transactions?.length > 0 && (
                <>
                  <ReplyTable transactions={msg.transactions} />
                  <ChatDownload transactions={msg.transactions} />
                </>
              )}
            </div>
          </div>
        ))}
        {loading && (
          <div className="message assistant">
            <span className="message-avatar"><SparkIcon /></span>
            <div className="message-bubble">
              <span className="typing" aria-label="Assistant is typing"><i /><i /><i /></span>
            </div>
          </div>
        )}
      </div>
      {error && <div className="chat-error">{error}</div>}
      {requireLogin && gated && (
        <div className="chat-gate" role="status">
          <p>
            Asking questions needs a free account, with {FREE_SIGNUP_PAGES} pages free.
            After you sign up, we&rsquo;ll reopen this statement so you can ask.
          </p>
          <button type="button" className="chat-gate-btn" onClick={() => onRequireLogin?.()}>
            Create free account
          </button>
        </div>
      )}
      {messages.length > 0 && (
        <p className="chat-tip">
          Tip: ask for any transactions, like &ldquo;all payments to John in March&rdquo;, and download them as Excel or CSV.
        </p>
      )}
      <form
        className="chat-input-wrap"
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="e.g. Show all transactions from John"
          aria-label="Ask about your statement"
          disabled={disabled || loading}
        />
        <button
          type="submit"
          aria-label="Send"
          disabled={disabled || loading || (!requireLogin && !input.trim())}
        >
          <SendIcon />
        </button>
      </form>
    </section>
  );
}
