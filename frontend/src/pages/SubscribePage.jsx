import { useEffect, useRef, useState } from "react";
import { LANDING_URL } from "../lib/seo";
import { useAuth } from "../contexts/AuthContext";
import { createCheckoutSession, getBillingBalance, getUsage, startPaidSignup } from "../api/client";
import { getPendingReferral } from "../lib/referral";
import { LOW_PAGES_OFFER, getOffer } from "../lib/offer";
import SignupLayout, { BenefitList, SecurityList, ValuePanel } from "../components/SignupLayout";
import { PLAN_PAGES, PLAN_PRICE } from "../lib/pricing";

/**
 * /subscribe: the pricing page's "Get Monthly" button.
 * Signed out: guest Stripe Checkout (pay first; the account is created after payment).
 * Signed in: the normal subscription checkout for that account (or Account if already subscribed).
 */
export default function SubscribePage() {
  const { user, accessToken, loading: authLoading } = useAuth();
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const started = useRef(-1);

  useEffect(() => {
    if (authLoading || started.current === attempt) return;
    started.current = attempt;
    setError("");
    (async () => {
      try {
        let url;
        if (user && accessToken) {
          const [balance, usage] = await Promise.all([
            getBillingBalance(accessToken).catch(() => null),
            getUsage().catch(() => null), // free_month_offer: running out and never subscribed
          ]);
          if (balance?.subscription_active) {
            window.location.replace("/settings");
            return;
          }
          const offer = getOffer(user) ?? (usage?.free_month_offer ? LOW_PAGES_OFFER : null);
          url = await createCheckoutSession("subscription", user.email ?? undefined, offer, accessToken);
        } else {
          url = await startPaidSignup(getPendingReferral());
        }
        if (!url) throw new Error("Couldn't start checkout. Please try again.");
        window.location.assign(url);
      } catch (e) {
        setError(e.message || "Couldn't start checkout. Please try again.");
      }
    })();
  }, [user, accessToken, authLoading, attempt]);

  return (
    <SignupLayout
      aside={
        <ValuePanel eyebrow="Monthly plan" title={`$${PLAN_PRICE}/month for ${PLAN_PAGES} pages`} lead="Cancel anytime. No annual contract.">
          <BenefitList items={[`${PLAN_PAGES} statement pages every month`, "CSV & Excel export, AI categorization", "Ask your statements questions"]} />
          <SecurityList />
        </ValuePanel>
      }
    >
      {error ? (
        <div className="su-state" role="alert">
          <span className="su-state-icon su-state-icon--warn" aria-hidden>!</span>
          <h2 className="su-title">Checkout didn&apos;t open</h2>
          <p className="su-sub">{error}</p>
          <div className="su-state-actions">
            <button type="button" className="su-btn su-btn-primary" onClick={() => setAttempt((a) => a + 1)}>Try again</button>
            <a href={`${LANDING_URL}#pricing`} className="su-btn su-btn-secondary">Back to pricing</a>
          </div>
        </div>
      ) : (
        <div className="su-state" role="status" aria-live="polite">
          <span className="su-state-icon"><span className="su-spinner" /></span>
          <h2 className="su-title">Taking you to secure checkout…</h2>
          <p className="su-sub">Payment is handled by Stripe. You&apos;ll set up your login right after paying.</p>
        </div>
      )}
    </SignupLayout>
  );
}
