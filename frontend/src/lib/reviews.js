/**
 * Review reward: signed-in users running low on pages are offered 100 pack pages for a G2
 * review (any rating, so it complies with G2's incentive rules and the FTC review rule).
 * Trustpilot bans incentivized reviews, so it only gets a plain link with no reward.
 * Set VITE_G2_REVIEW_URL to an empty string to turn the card off.
 */
export const G2_REVIEW_URL =
  import.meta.env.VITE_G2_REVIEW_URL ?? "https://www.g2.com/products/bank-statement-scanner/take_survey";
export const TRUSTPILOT_REVIEW_URL = import.meta.env.VITE_TRUSTPILOT_REVIEW_URL || "";
export const REVIEW_REWARD_PAGES = 100; // keep in sync with backend store.REVIEW_REWARD_PAGES
export const REVIEW_PROMPT_AT_PAGES = 10;
export const REVIEW_PROMPT_AFTER_SCANS = 3;

const DISMISSED_KEY = "bss_review_reward_dismissed_at";
const SNOOZE_MS = 7 * 24 * 60 * 60 * 1000;

function dismissedRecently() {
  try {
    const at = Number(localStorage.getItem(DISMISSED_KEY) || 0);
    return at > 0 && Date.now() - at < SNOOZE_MS;
  } catch {
    return false;
  }
}

export function snoozeReviewReward() {
  try {
    localStorage.setItem(DISMISSED_KEY, String(Date.now()));
  } catch {
    /* storage blocked: the card may show again next visit, which is harmless */
  }
}

/**
 * Show the offer to a signed-in user who has run a few scans (so they've seen it work) or is
 * running low on pages, unless they've already claimed it or snoozed it.
 */
export function reviewRewardDue(usage) {
  if (!G2_REVIEW_URL || !usage?.authenticated) return false;
  if (trustpilotAskDue(usage)) return false; // subscribers get the Trustpilot ask instead; one card at a time
  if (usage.review_claim != null) return false; // pending, granted, rejected or unknown
  const left = usage.pages_remaining;
  const scans = usage.scan_count ?? 0;
  // Running low only counts after a scan: a new account starts with just a few free pages.
  const runningLow = scans > 0 && left != null && left <= REVIEW_PROMPT_AT_PAGES;
  const regular = scans >= REVIEW_PROMPT_AFTER_SCANS;
  if (!runningLow && !regular) return false;
  return !dismissedRecently();
}

/**
 * Trustpilot ask for paying subscribers: a plain request with no reward (Trustpilot bans
 * incentivized reviews). Shown once they've run a few scans; "Not now" snoozes it for 7 days,
 * and opening Trustpilot hides it for good on this browser.
 */
const TRUSTPILOT_DISMISSED_KEY = "bss_trustpilot_ask_dismissed_at";
const TRUSTPILOT_DONE_KEY = "bss_trustpilot_ask_done";

export function trustpilotAskDue(usage) {
  if (!TRUSTPILOT_REVIEW_URL || !usage?.authenticated || !usage.subscription_active) return false;
  if ((usage.scan_count ?? 0) < REVIEW_PROMPT_AFTER_SCANS) return false;
  try {
    if (localStorage.getItem(TRUSTPILOT_DONE_KEY)) return false;
    const at = Number(localStorage.getItem(TRUSTPILOT_DISMISSED_KEY) || 0);
    return !(at > 0 && Date.now() - at < SNOOZE_MS);
  } catch {
    return true;
  }
}

/** `opened`: they clicked through to Trustpilot, so never ask again; otherwise snooze. */
export function closeTrustpilotAsk(opened) {
  try {
    if (opened) localStorage.setItem(TRUSTPILOT_DONE_KEY, "1");
    else localStorage.setItem(TRUSTPILOT_DISMISSED_KEY, String(Date.now()));
  } catch {
    /* storage blocked: the card may show again next visit, which is harmless */
  }
}
