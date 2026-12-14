import { useEffect, useMemo, useRef, useState } from "react";
import { exportDocument } from "../api/client";
import { trackEvent } from "../lib/analytics";
import { docTypeLabel } from "../lib/docTypes";
import "./ResultsTable.css";
import "./DocumentResults.css";

const FLAGS_KEY = "_flags";
const PAGE_ROWS = 300;
const FLAG_TEXT = {
  unreadable: "Couldn't read this value in the expected format. It's shown as printed; please check it.",
  unverified: "We couldn't find this exact value in the original document. Please check it against the PDF.",
};
const DOWNLOADS = [
  { format: "xlsx", label: "Excel (.xlsx)" },
  { format: "csv", label: "CSV" },
  { format: "json", label: "JSON" },
];

function money(value, currency) {
  const n = Number(value);
  if (value === "" || value == null || Number.isNaN(n)) return value;
  try {
    return currency
      ? n.toLocaleString(undefined, { style: "currency", currency, minimumFractionDigits: 2 })
      : n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  } catch {
    return n.toFixed(2);
  }
}

function display(value, type, currency) {
  if (value === "" || value == null) return "";
  if (type === "money") return money(value, currency);
  return String(value);
}

function countFlags(doc) {
  let n = (doc.fields || []).filter((f) => f.flag).length;
  for (const t of doc.tables || []) for (const r of t.rows || []) n += Object.keys(r[FLAGS_KEY] || {}).length;
  return n;
}

/** A value that turns into a text box on click; Enter/blur saves, Escape cancels. */
function EditableCell({ value, type, currency, flag, onSave, multiline, label }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value ?? "");
  const ref = useRef(null);
  useEffect(() => {
    if (editing) ref.current?.focus();
  }, [editing]);

  const commit = () => {
    setEditing(false);
    if (draft !== (value ?? "")) onSave(draft);
  };

  if (editing) {
    const props = {
      ref,
      className: "doc-cell-input",
      value: draft,
      "aria-label": label,
      onChange: (e) => setDraft(e.target.value),
      onBlur: commit,
      onKeyDown: (e) => {
        if (e.key === "Escape") {
          setDraft(value ?? "");
          setEditing(false);
        } else if (e.key === "Enter" && !(multiline && e.shiftKey)) {
          e.preventDefault();
          commit();
        }
      },
    };
    return multiline ? <textarea rows={4} {...props} /> : <input type="text" {...props} />;
  }
  return (
    <button
      type="button"
      className={`doc-cell ${flag ? "doc-cell--flagged" : ""} ${type === "money" || type === "number" ? "doc-cell--num" : ""}`}
      title={flag ? FLAG_TEXT[flag] : "Click to edit"}
      onClick={() => {
        setDraft(value ?? "");
        setEditing(true);
      }}
    >
      {display(value, type, currency) || <span className="doc-cell-empty">—</span>}
    </button>
  );
}

function DownloadButton({ doc, onError }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(null);
  const wrapRef = useRef(null);
  useEffect(() => {
    if (!open) return;
    const close = (e) => {
      if (e.type === "keydown" ? e.key === "Escape" : !wrapRef.current?.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  const download = async (format) => {
    setBusy(format);
    try {
      await exportDocument(doc, format);
      trackEvent("export_download", { format, kind: "document", doc_type: doc.doc_type });
      setOpen(false);
    } catch (e) {
      onError?.(e.message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="download-menu" ref={wrapRef}>
      <button type="button" className="download-btn download-menu-trigger" onClick={() => setOpen((o) => !o)} aria-haspopup="menu" aria-expanded={open}>
        Download
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>
      {open && (
        <div className="download-menu-panel" role="menu">
          {DOWNLOADS.map(({ format, label }) => (
            <button key={format} type="button" role="menuitem" className="download-menu-item" onClick={() => download(format)} disabled={!!busy}>
              {busy === format ? "Preparing…" : label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/**
 * Results of a general document scan (invoice, phone bill, toll record, diary...): the fields read
 * from the document, the totals check, and each table, all editable. Every edit calls
 * onChange(nextDocument); the parent saves it. Flagged cells (unreadable / not found in the PDF)
 * are highlighted until edited.
 */
export default function DocumentResults({ document: doc, onChange, onDownloadError, readOnly = false }) {
  const tables = doc.tables || [];
  const [tab, setTab] = useState(0);
  const [shown, setShown] = useState(PAGE_ROWS);
  const active = tables[Math.min(tab, Math.max(0, tables.length - 1))];
  const flags = useMemo(() => countFlags(doc), [doc]);
  const currency = doc.currency || null;

  useEffect(() => setShown(PAGE_ROWS), [tab]);

  const setField = (i, value) => {
    const fields = doc.fields.map((f, j) => (j === i ? { ...f, value, flag: null } : f));
    onChange?.({ ...doc, fields });
  };

  const setCell = (ti, ri, key, value) => {
    const nextTables = tables.map((t, j) => {
      if (j !== ti) return t;
      const rows = t.rows.map((r, k) => {
        if (k !== ri) return r;
        const rest = { ...(r[FLAGS_KEY] || {}) };
        delete rest[key];
        const next = { ...r, [key]: value };
        if (Object.keys(rest).length) next[FLAGS_KEY] = rest;
        else delete next[FLAGS_KEY];
        return next;
      });
      return { ...t, rows };
    });
    onChange?.({ ...doc, tables: nextTables });
  };

  const rows = active?.rows || [];

  return (
    <div className="doc-results">
      <section className="results-section">
        <div className="results-header">
          <div>
            <span className="doc-type-badge">{docTypeLabel(doc.doc_type, true)}</span>
            <h2 className="doc-title">{doc.title || "Document"}</h2>
          </div>
          <div className="results-header-actions">
            <DownloadButton doc={doc} onError={onDownloadError} />
          </div>
        </div>

        {(doc.checks || []).map((c, i) => (
          <p key={i} className={`doc-check doc-check--${c.status}`} role="status">
            {c.status === "pass" ? "✓ " : ""}
            <strong>{c.table}</strong> ({c.column}) add up to <strong>{money(c.actual, currency)}</strong>
            {c.status === "pass"
              ? `, matching "${c.field}" on the document.`
              : `; the document's "${c.field}" is ${money(c.expected, currency)}. Bills often include charges outside the itemised rows, so check whether anything is missing.`}
          </p>
        ))}
        {flags > 0 && (
          <p className="doc-flag-note" role="status">
            <span className="doc-flag-swatch" aria-hidden /> {flags} value{flags === 1 ? "" : "s"} highlighted for a check against the PDF. Click a value to correct it.
          </p>
        )}

        {doc.fields?.length > 0 && (
          <dl className="doc-fields">
            {doc.fields.map((f, i) => (
              <div key={`${f.name}-${i}`} className="doc-field">
                <dt>{f.name}</dt>
                <dd>
                  {readOnly ? (
                    display(f.value, f.type, currency)
                  ) : (
                    <EditableCell value={f.value} type={f.type} currency={currency} flag={f.flag} label={f.name} onSave={(v) => setField(i, v)} />
                  )}
                </dd>
              </div>
            ))}
          </dl>
        )}
      </section>

      {tables.length > 0 && (
        <section className="results-section">
          {tables.length > 1 ? (
            <div className="doc-tabs" role="tablist" aria-label="Tables in this document">
              {tables.map((t, i) => (
                <button
                  key={i}
                  type="button"
                  role="tab"
                  aria-selected={i === tab}
                  className={`doc-tab ${i === tab ? "doc-tab--active" : ""}`}
                  onClick={() => setTab(i)}
                >
                  {t.name || `Table ${i + 1}`} <span className="doc-tab-count">{t.rows.length.toLocaleString()}</span>
                </button>
              ))}
            </div>
          ) : (
            <div className="results-header">
              <h2>
                {active.name || "Rows"} <span className="doc-tab-count">{rows.length.toLocaleString()}</span>
              </h2>
            </div>
          )}

          {rows.length === 0 ? (
            <p className="doc-empty">No rows were found in this table.</p>
          ) : (
            <div className="doc-table-wrap">
              <table className="doc-table">
                <thead>
                  <tr>
                    {active.columns.map((c) => (
                      <th key={c.key} className={c.type === "money" || c.type === "number" ? "doc-th--num" : ""}>{c.label}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.slice(0, shown).map((r, ri) => (
                    <tr key={ri}>
                      {active.columns.map((c) => {
                        const flag = r[FLAGS_KEY]?.[c.key];
                        const long = c.type === "text" && String(r[c.key] || "").length > 80;
                        return (
                          <td key={c.key} className={long ? "doc-td--long" : ""}>
                            {readOnly ? (
                              <span className={flag ? "doc-cell doc-cell--flagged" : "doc-cell"} title={flag ? FLAG_TEXT[flag] : undefined}>
                                {display(r[c.key], c.type, currency)}
                              </span>
                            ) : (
                              <EditableCell
                                value={r[c.key]}
                                type={c.type}
                                currency={currency}
                                flag={flag}
                                multiline={c.type === "text"}
                                label={`${c.label}, row ${ri + 1}`}
                                onSave={(v) => setCell(Math.min(tab, tables.length - 1), ri, c.key, v)}
                              />
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {rows.length > shown && (
            <button type="button" className="doc-more" onClick={() => setShown((n) => n + PAGE_ROWS)}>
              Show more rows ({(rows.length - shown).toLocaleString()} left)
            </button>
          )}
        </section>
      )}
    </div>
  );
}
