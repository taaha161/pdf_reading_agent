import { useEffect, useState } from "react";
import { createCheckoutSession } from "../api/client";
import { trackEvent } from "../lib/analytics";
import { LOW_PAGES_OFFER } from "../lib/offer";
import { PLAN_PAGES, PLAN_PRICE } from "../lib/pricing";
import "./FreeMonthBanner.css";

/**
 * First month free, shown on every app page once a never-subscribed user is down to a few
 * pages (the server decides: usage.free_month_offer). No dismiss: it stays until they subscribe.
 * Checkout applies the lowpages1m offer as a 30-day trial. A card is collected; nothing is charged today.
 */
export default function FreeMonthBanner({ pagesLeft, email }) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    trackEvent("free_month_banner_shown", { pages_left: pagesLeft });
    // One impression per mount; the balance ticking down isn't a new one.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const claim = async () => {
    setLoading(true);
    setError(null);
    trackEvent("free_month_banner_click", { pages_left: pagesLeft });
    try {
      const url = await createCheckoutSession("subscription", email || undefined, LOW_PAGES_OFFER);
      if (!url) throw new Error("Couldn't start checkout. Please try again.");
      window.location.href = url;
    } catch (err) {
      setError(err.message || "Couldn't start checkout. Please try again.");
      setLoading(false);
    }
  };

  const left = Math.max(0, pagesLeft ?? 0);
  const leftLabel = left === 0 ? "You're out of pages" : `${left} ${left === 1 ? "page" : "pages"} left`;

  return (
    <section className="free-month-banner" aria-labelledby="free-month-title">
      <div className="free-month-banner-copy">
        <p className="free-month-banner-eyebrow">{leftLabel}</p>
        <h2 id="free-month-title" className="free-month-banner-title">
          Your first month is <mark>free</mark>
        </h2>
        <p className="free-month-banner-sub">
          {PLAN_PAGES} pages a month, $0 today. ${PLAN_PRICE}/month after that. Cancel anytime before your first charge.
        </p>
        {error && (
          <p className="free-month-banner-error" role="alert">
            {error}
          </p>
        )}
      </div>
      <button type="button" className="free-month-banner-cta" onClick={claim} disabled={loading}>
        {loading ? "Redirecting…" : "Claim free month"}
      </button>
    </section>
  );
}
