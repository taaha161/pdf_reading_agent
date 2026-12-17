import { useEffect, useRef } from "react";
import { trackEvent } from "../lib/analytics";
import { TRUSTPILOT_REVIEW_URL } from "../lib/reviews";
import "./FeedbackPrompt.css";
import "./ReviewRewardCard.css";

function StarIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinejoin="round" aria-hidden>
      <path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z" />
    </svg>
  );
}

function CloseIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
      <path d="M6 6l12 12M18 6 6 18" />
    </svg>
  );
}

/**
 * Trustpilot review ask for subscribers. No reward: Trustpilot bans incentivized reviews.
 * Same non-modal corner shell as the feedback prompt. `onClose(opened)`.
 */
export default function TrustpilotAskCard({ onClose }) {
  const cardRef = useRef(null);

  useEffect(() => {
    trackEvent("trustpilot_ask_shown");
  }, []);

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape" && cardRef.current?.contains(document.activeElement)) onClose(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div ref={cardRef} className="feedback-card" role="dialog" aria-modal="false" aria-labelledby="trustpilot-card-title">
      <button type="button" className="feedback-card-close" onClick={() => onClose(false)} aria-label="Close">
        <CloseIcon />
      </button>
      <div className="feedback-card-head">
        <span className="feedback-card-icon">
          <StarIcon />
        </span>
        <div>
          <p className="feedback-card-eyebrow">Thanks for subscribing</p>
          <h2 id="trustpilot-card-title" className="feedback-card-title">
            Would you review us on Trustpilot?
          </h2>
        </div>
      </div>
      <p className="feedback-card-sub review-card-body">
        A short, honest review helps other accountants and bookkeepers find us. It takes about a minute.
      </p>
      <div className="feedback-card-actions">
        <button type="button" className="feedback-card-btn feedback-card-btn--ghost" onClick={() => onClose(false)}>
          Not now
        </button>
        <a
          href={TRUSTPILOT_REVIEW_URL}
          target="_blank"
          rel="noopener"
          className="feedback-card-btn feedback-card-btn--primary review-card-cta"
          onClick={() => {
            trackEvent("trustpilot_ask_click");
            onClose(true);
          }}
        >
          Review on Trustpilot
        </a>
      </div>
    </div>
  );
}
