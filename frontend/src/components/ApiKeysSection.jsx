import { useEffect, useState } from "react";
import { createApiKey, listApiKeys, revokeApiKey } from "../api/client";

const DOCS_URL = "https://bankstatementscanner.com/developers";

const formatWhen = (iso) =>
  iso ? new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }) : "never";

/** Account settings: create, copy (once) and revoke API keys for AI agents and scripts. */
export default function ApiKeysSection() {
  const [keys, setKeys] = useState(null);
  const [name, setName] = useState("");
  const [created, setCreated] = useState(null); // { name, key } shown once
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState({ type: "", text: "" });

  useEffect(() => {
    let cancelled = false;
    listApiKeys()
      .then((d) => !cancelled && setKeys(d.keys))
      .catch(() => !cancelled && setKeys([]));
    return () => { cancelled = true; };
  }, []);

  const run = async (fn) => {
    setBusy(true);
    setMsg({ type: "", text: "" });
    try {
      await fn();
    } catch (err) {
      setMsg({ type: "error", text: err.message || "Something went wrong. Please try again." });
    } finally {
      setBusy(false);
    }
  };

  const handleCreate = (e) => {
    e.preventDefault();
    const label = name.trim();
    if (!label) return;
    run(async () => {
      const k = await createApiKey(label);
      setCreated({ name: k.name, key: k.key });
      setCopied(false);
      setName("");
      setKeys((prev) => [{ id: k.id, name: k.name, prefix: k.prefix, created_at: k.created_at, last_used_at: null }, ...(prev || [])]);
    });
  };

  const handleRevoke = (id) =>
    run(async () => {
      await revokeApiKey(id);
      setKeys((prev) => prev.filter((k) => k.id !== id));
      setMsg({ type: "success", text: "Key revoked. Anything using it will stop working." });
    });

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(created.key);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <section className="account-settings-section" id="api-keys">
      <h2 className="account-settings-section-title">API keys</h2>
      <p className="account-settings-description">
        Let AI agents (Claude, ChatGPT, Cursor) and your own scripts scan statements for you. API scans use the same
        pages as your account. <a href={DOCS_URL} target="_blank" rel="noreferrer">Read the API docs</a>.
      </p>

      {created && (
        <div className="api-key-created" role="status">
          <p>
            <strong>Copy your new key now.</strong> You won&rsquo;t see it again.
          </p>
          <div className="api-key-created-row">
            <code className="api-key-value">{created.key}</code>
            <button type="button" className="auth-btn auth-btn-primary" onClick={handleCopy}>
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
          <button type="button" className="api-key-dismiss" onClick={() => setCreated(null)}>
            I&rsquo;ve saved it
          </button>
        </div>
      )}

      <form onSubmit={handleCreate} className="auth-form api-key-form">
        <label className="auth-label" htmlFor="api-key-name">Key name</label>
        <input
          id="api-key-name"
          type="text"
          className="auth-input"
          value={name}
          maxLength={60}
          onChange={(e) => setName(e.target.value)}
          placeholder="e.g. Claude agent"
          autoComplete="off"
        />
        <button type="submit" className="auth-btn auth-btn-primary" disabled={busy || !name.trim()}>
          {busy ? "Working…" : "Create API key"}
        </button>
      </form>

      {keys && keys.length > 0 && (
        <ul className="api-key-list">
          {keys.map((k) => (
            <li key={k.id} className="api-key-item">
              <div>
                <span className="api-key-name">{k.name}</span>
                <code className="api-key-prefix">{k.prefix}…</code>
                <span className="api-key-meta">
                  Created {formatWhen(k.created_at)} · last used {formatWhen(k.last_used_at)}
                </span>
              </div>
              <button type="button" className="api-key-revoke" disabled={busy} onClick={() => handleRevoke(k.id)}>
                Revoke
              </button>
            </li>
          ))}
        </ul>
      )}

      {msg.text && (
        <p className={`auth-message auth-message-${msg.type}`} role="alert">
          {msg.text}
        </p>
      )}
    </section>
  );
}
