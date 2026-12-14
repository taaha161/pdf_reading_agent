// Kinds of PDF the scanner reads. "statement" uses the bank statement pipeline (transactions,
// categories, reconciliation); the rest come back as fields + tables (backend document_presets.py).
export const STATEMENT = "statement";

export const DOC_TYPES = [
  { value: STATEMENT, label: "Bank or card statement", short: "Statement" },
  { value: "invoice", label: "Invoice or receipt", short: "Invoice" },
  { value: "phone_bill", label: "Phone bill / call records", short: "Phone records" },
  { value: "toll_record", label: "Toll records", short: "Tolls" },
  { value: "utility_bill", label: "Utility bill", short: "Utility bill" },
  { value: "diary", label: "Diary, log or journal", short: "Diary" },
  { value: "auto", label: "Other document (auto-detect)", short: "Document" },
];

const BY_VALUE = Object.fromEntries(DOC_TYPES.map((t) => [t.value, t]));

export function docTypeLabel(value, short = false) {
  const t = BY_VALUE[value] || BY_VALUE.auto;
  return short ? t.short : t.label;
}

export const isDocument = (docType) => !!docType && docType !== STATEMENT;
