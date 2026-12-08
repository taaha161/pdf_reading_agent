// Page-based pricing. Mirrors backend services/billing.py — keep in sync.
export const FREE_ANON_PAGES = 10; // without an account
export const FREE_SIGNUP_PAGES = 25; // one-time grant on signup, never expires (older accounts: 100 for 30 days)
export const PLAN_PAGES = 150; // per month on the paid plan (resets each cycle)
export const PLAN_PRICE = 10; // USD / month
export const ACCURATE_MULTIPLIER = 2; // High accuracy mode uses 2 pages per PDF page

// Page packs never expire. The small packs are add-ons for monthly subscribers only.
export const PAGE_PACKS = [
  { id: "10", pages: 10, price: 2 },
  { id: "30", pages: 30, price: 5 },
  { id: "100", pages: 100, price: 10 },
];
// Without a subscription, pages are sold only as this bulk pack.
export const BULK_PACK = { id: "450", pages: 450, price: 49.99 };

/**
 * "May 3" style date for a free-pages expiry. Empty when there is none to show: new grants
 * don't expire (stored as a far-future date), only grants made before Dec 2026 do.
 */
export function formatExpiry(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime()) || d.getTime() - Date.now() > 365 * 24 * 60 * 60 * 1000) return "";
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
