// Shared copy for the general document landing pages (DocumentPage.astro). Every claim here must
// match the app: backend/services/document_agent.py (reading + checks) and document_export.py
// (downloads). Bank statements keep their own pages and pipeline.
import { FREE_ANON_PAGES, FREE_SIGNUP_PAGES, PRICING_SUMMARY } from './consts';

export interface DocPageLink { href: string; label: string; docType: string; blurb: string }

// One entry per landing page, used by the hub and for cross-links.
export const DOCUMENT_PAGES: DocPageLink[] = [
  { href: '/invoice-to-excel', label: 'Invoice to Excel', docType: 'invoice', blurb: 'Vendor, invoice number, dates, totals and every line item, in a spreadsheet.' },
  { href: '/receipt-scanner', label: 'Receipt scanner', docType: 'invoice', blurb: 'Receipt PDFs to rows with merchant, date, items, tax and total.' },
  { href: '/phone-bill-to-excel', label: 'Phone bill to Excel', docType: 'phone_bill', blurb: 'Itemised call and text records with real dates, times and durations.' },
  { href: '/toll-statement-to-excel', label: 'Toll statement to Excel', docType: 'toll_record', blurb: 'Every trip with date, time, toll point and amount.' },
];

export const HUB_PATH = '/document-converter';

/** The "what you get" items every document page shares, after its own. */
export const SHARED_FEATURES = [
  { title: 'Flagged, never guessed', body: 'Every date, amount and phone number is checked against the text of your PDF. A value that can’t be read cleanly, or isn’t found in the document, is highlighted for you to check. Nothing is silently dropped.' },
  { title: 'Edit before you download', body: 'Click any value to correct it. Highlighted cells clear once you fix them, and the download includes your edits.' },
  { title: 'Excel, CSV or JSON', body: 'Excel gives a Details sheet plus one sheet per table, with real dates and numbers. CSV gives one file per table (zipped when there are several). JSON keeps the full structure for your own tools.' },
];

export const sharedFaqs = (noun: string) => [
  { q: `Is it free to convert a ${noun}?`, a: `You can convert ${FREE_ANON_PAGES} pages free without an account and ${FREE_SIGNUP_PAGES} more when you sign up, no card needed. After that: ${PRICING_SUMMARY}` },
  { q: 'Does it work with scanned PDFs or photos?', a: 'Scanned PDFs are read with OCR. Photos need to be saved as a PDF first (most phone scanner apps and the iPhone Notes and Files apps can do this). Clear, straight scans give the best results.' },
  { q: 'How do I know the numbers are right?', a: 'Every date, amount and phone number is checked against the text of the PDF, and anything that doesn’t match is highlighted in the results and in the Excel file. Where the document prints a total, the rows are added up and compared with it.' },
  { q: 'Is my document stored?', a: 'Signed-in conversions are saved to your dashboard, encrypted, so you can reopen and edit them. Turn on incognito mode to convert without saving anything, and delete saved documents any time.' },
];
