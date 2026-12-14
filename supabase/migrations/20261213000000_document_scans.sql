-- General document scanning (invoices, phone bills, toll records, diaries...).
-- jobs.doc_type: 'statement' for bank/credit card statements (the transaction pipeline), otherwise
-- the document kind. job_payloads.document holds the extracted fields + tables of a non-statement
-- scan; it sits on job_payloads so purge, incognito and account deletion remove it with the rest.
-- Idempotent.
ALTER TABLE public.jobs ADD COLUMN IF NOT EXISTS doc_type TEXT NOT NULL DEFAULT 'statement';
ALTER TABLE public.job_payloads ADD COLUMN IF NOT EXISTS document JSONB;
