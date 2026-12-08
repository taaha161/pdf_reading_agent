import { useEffect, useRef, useState } from "react";
import { exportTransactions } from "../api/client";
import { trackEvent } from "../lib/analytics";

const OPTIONS = [
  { format: "xlsx", group: "Excel (.xlsx)" },
  { format: "csv", group: "CSV" },
];

// Import-ready CSVs: signed amounts, one date format, rows only (the app assigns accounts).
const ACCOUNTING_OPTIONS = [
  { format: "quickbooks", label: "QuickBooks Online" },
  { format: "xero", label: "Xero" },
];

function ChevronIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="m6 9 6 6 6-6" />
    </svg>
  );
}

/**
 * "Download" button with CSV / Excel, with or without categories.
 * kind="summary" downloads the category totals table instead (no category toggle).
 */
export default function DownloadMenu({ transactions, onError, kind = "transactions", reconciliation = null, currency = null }) {
  const isSummary = kind === "summary";
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(null);
  const wrapRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e) => {
      if (!wrapRef.current?.contains(e.target)) setOpen(false);
    };
    const onKey = (e) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const download = async (format, includeCategories) => {
    const key = `${format}-${includeCategories}`;
    setBusy(key);
    try {
      await exportTransactions(transactions, { format, includeCategories, kind, reconciliation, currency });
      if (format === "quickbooks" || format === "xero") trackEvent("accounting_export", { format });
      trackEvent("export_download", { format, kind, categories: includeCategories !== false });
      setOpen(false);
    } catch (e) {
      onError?.(e.message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="download-menu" ref={wrapRef}>
      <button
        type="button"
        className="download-btn download-menu-trigger"
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="menu"
        aria-expanded={open}
      >
        Download
        <ChevronIcon />
      </button>
      {open && (
        <div className="download-menu-panel" role="menu">
          {isSummary && OPTIONS.map(({ format, group }) => {
            const key = `${format}-true`;
            return (
              <button
                key={key}
                type="button"
                role="menuitem"
                className="download-menu-item"
                onClick={() => download(format, true)}
                disabled={busy !== null}
              >
                <span>{group}</span>
                {busy === key && <span className="download-menu-spinner" aria-label="Downloading" />}
              </button>
            );
          })}
          {!isSummary && OPTIONS.map(({ format, group }) => (
            <div key={format} className="download-menu-group" role="group" aria-label={group}>
              <p className="download-menu-heading">{group}</p>
              {[true, false].map((withCategories) => {
                const key = `${format}-${withCategories}`;
                return (
                  <button
                    key={key}
                    type="button"
                    role="menuitem"
                    className="download-menu-item"
                    onClick={() => download(format, withCategories)}
                    disabled={busy !== null}
                  >
                    <span>{withCategories ? "With categories" : "Without categories"}</span>
                    {busy === key && <span className="download-menu-spinner" aria-label="Downloading" />}
                  </button>
                );
              })}
            </div>
          ))}
          {!isSummary && (
            <div className="download-menu-group" role="group" aria-label="Accounting import">
              <p className="download-menu-heading">Accounting import (.csv)</p>
              {ACCOUNTING_OPTIONS.map(({ format, label }) => {
                const key = `${format}-false`;
                return (
                  <button
                    key={key}
                    type="button"
                    role="menuitem"
                    className="download-menu-item"
                    onClick={() => download(format, false)}
                    disabled={busy !== null}
                  >
                    <span>{label}</span>
                    {busy === key && <span className="download-menu-spinner" aria-label="Downloading" />}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
