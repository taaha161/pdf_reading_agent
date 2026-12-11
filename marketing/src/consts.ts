// Central site constants — single source of truth for SEO + schema.
export const SITE_URL = (import.meta.env.PUBLIC_SITE_URL || 'https://bankstatementscanner.com').replace(/\/$/, '');
export const SITE_NAME = 'Bank Statement Scanner';
export const SITE_TAGLINE = 'Convert bank statements, then ask them anything.';
export const SITE_DESCRIPTION =
  'Convert bank statement PDFs into categorized Excel or CSV, then ask the AI for any transactions (like everything from John) and download just those.';
export const OG_IMAGE = `${SITE_URL}/og-image.png?v=2`; // bump v to refresh social caches
export const SUPPORT_EMAIL = 'team@bankstatementscanner.com';
/** Support phone, shown on /about and /contact and in Organization schema. */
export const SUPPORT_PHONE = '+1 (847) 834-4295';
export const SUPPORT_PHONE_E164 = '+18478344295';
export const LEGAL_ENTITY = 'CARC Labs LLC';

/** Stable JSON-LD @ids so every page's entities resolve to one Organization, WebSite and app. */
export const ORG_ID = `${SITE_URL}/#organization`;
export const WEBSITE_ID = `${SITE_URL}/#website`;
export const APP_ID = `${SITE_URL}/#app`;

/** Absolute canonical URL for a path (no trailing slash except root). */
export function canonical(path: string): string {
  if (!path || path === '/') return `${SITE_URL}/`;
  return `${SITE_URL}/${path.replace(/^\/+|\/+$/g, '')}`;
}

/**
 * Upload size limits in MB by tier. Match frontend/src/lib/fileSize.js and backend/main.py
 * (the server enforces them; /scanner shows each visitor their own limit).
 */
export const MAX_UPLOAD_MB_GUEST = 20;
export const MAX_UPLOAD_MB_FREE_ACCOUNT = 30;
export const MAX_UPLOAD_MB_PAID = 50;

/**
 * Page-based pricing. Matches backend/services/billing.py and frontend/src/lib/pricing.js.
 * A "page" is one PDF page; High accuracy mode uses ACCURATE_MULTIPLIER pages per PDF page.
 */
export const FREE_ANON_PAGES = 10; // without an account
export const FREE_SIGNUP_PAGES = 25; // one-time grant on signup, no card, never expires
export const PLAN_PRICE = 10; // USD per month
export const PLAN_PAGES = 150; // pages per month on the plan (reset each cycle)
export const ACCURATE_MULTIPLIER = 2;
/** Add-on packs, for monthly subscribers only. Never expire. */
export const PAGE_PACKS = [
  { pages: 10, price: 2 },
  { pages: 30, price: 5 },
  { pages: 100, price: 10 },
] as const;
export const PACKS_TEXT = PAGE_PACKS.map((p) => `${p.pages} pages for $${p.price}`).join(', ');
/** Without a subscription, pages are sold only as this one-time bulk pack. Never expires. */
export const BULK_PACK = { pages: 450, price: 49.99 } as const;
export const BULK_PACK_TEXT = `${BULK_PACK.pages} pages for $${BULK_PACK.price}`;

/** Short free-offer label for CTAs and badges. */
export const FREE_LABEL = `${FREE_SIGNUP_PAGES} pages free`;
/** One-paragraph pricing answer, reused by FAQs across the site. */
export const PRICING_SUMMARY =
  `You pay per PDF page. Try ${FREE_ANON_PAGES} pages free without an account. Sign up for ` +
  `${FREE_SIGNUP_PAGES} more pages free, no credit card required. After that, the plan is $${PLAN_PRICE} a month for ` +
  `${PLAN_PAGES} pages, and subscribers can add page packs anytime: ${PACKS_TEXT} (paused if you cancel, back when you resubscribe). Not ready to subscribe? Buy ` +
  `${BULK_PACK_TEXT} once. Pack pages never expire. Cancel anytime.`;

/**
 * Official profiles of the site/company (LinkedIn page, X, Crunchbase, Product Hunt, Wikidata…).
 * Emitted as schema.org `sameAs` on the Organization/WebApplication JSON-LD and linked on /about.
 * Add only URLs that exist and that you control.
 */
export const SAME_AS: string[] = [
  'https://www.linkedin.com/company/144061258',
  'https://www.g2.com/products/bank-statement-scanner/reviews',
  'https://www.trustpilot.com/review/bankstatementscanner.com',
];

/**
 * Public review profile (Trustpilot/G2). Empty = review links stay hidden.
 * Fill in once the profile exists.
 */
export const REVIEW_URL = '';

/**
 * Founder block on the homepage. Leave null to hide the section.
 * TODO(owner): fill with real details and add the photo to marketing/public/.
 */
export const FOUNDER: null | {
  name: string;
  role: string;
  photo: string; // path under /public, e.g. '/founder.jpg'
  linkedin?: string;
  story: string;
} = null;

/** Byline on every blog post (visible and in BlogPosting JSON-LD). */
export const AUTHOR = { name: 'Taaha Rauf', url: 'https://carclabs.com', org: 'CARC Labs' } as const;
/** Founder, named on /about and as Organization.founder (the homepage FounderBlock still needs FOUNDER). */
export const FOUNDER_NAME = AUTHOR.name;

/** Hero product video. Leave src empty to show the static demo only. */
export const HERO_VIDEO = { src: '', poster: '' };

/**
 * Public API + MCP server for AI agents (backend/api_v1.py, backend/mcp_server.py).
 * Override with PUBLIC_API_BASE_URL once a custom api. subdomain points at the backend.
 */
export const API_BASE_URL = (import.meta.env.PUBLIC_API_BASE_URL || 'https://pdf-reading-agent.onrender.com').replace(/\/$/, '');
export const MCP_URL = `${API_BASE_URL}/mcp`;
export const OPENAPI_URL = `${API_BASE_URL}/v1/openapi.json`;
export const API_KEYS_URL = 'https://app.bankstatementscanner.com/settings#api-keys';
export const API_PRICING_SUMMARY =
  `The API and MCP server use the same pages as the web app: 1 page per PDF page (${ACCURATE_MULTIPLIER} in accurate mode). ` +
  `Every account gets ${FREE_SIGNUP_PAGES} pages free to try it, then $${PLAN_PRICE} a month for ${PLAN_PAGES} pages or ${BULK_PACK_TEXT} once.`;
