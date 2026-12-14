import { getPostBySlug } from "../pages/blogPosts";

/**
 * Route → meta map for document title and description.
 * Used by PageMeta to set <title>, <meta name="description">, and canonical per route.
 */
const APP_NAME = "Bank Statement Scanner";

const defaultDescription =
  "Convert bank statement PDFs into categorized Excel or CSV, then ask the AI for any transactions (like everything from John) and download just those.";

const BLOG_INDEX_META = {
  title: `Blog — ${APP_NAME}`,
  description:
    "Tips and guides on using Bank Statement Scanner for accountants, small businesses, and personal finance.",
};

/** @type {Record<string, { title: string; description: string }>} */
export const ROUTE_META = {
  "/": {
    title: `${APP_NAME} — Convert bank statements, then ask them anything.`,
    description: defaultDescription,
  },
  "/login": {
    title: `Log in — ${APP_NAME}`,
    description: "Log in to your account to access your statement jobs and dashboard.",
  },
  "/signup": {
    title: `Sign up — ${APP_NAME}`,
    description: "Create an account to save your statement jobs and access them from any device.",
  },
  "/forgot-password": {
    title: `Forgot password — ${APP_NAME}`,
    description: "Reset your password for Bank Statement Scanner.",
  },
  "/reset-password": {
    title: `Set new password — ${APP_NAME}`,
    description: "Set a new password for your account.",
  },
  "/privacy-policy": {
    title: `Privacy Policy — ${APP_NAME}`,
    description: "Privacy policy for Bank Statement Scanner. How we collect, use, and protect your data.",
  },
  "/terms-of-service": {
    title: `Terms of Service — ${APP_NAME}`,
    description: "Terms of service for Bank Statement Scanner.",
  },
  "/contact": {
    title: `Help Center / Contact — ${APP_NAME}`,
    description:
      "Contact Bank Statement Scanner for product questions, billing, technical help, or partnerships. Send a message or email team@bankstatementscanner.com.",
  },
  "/feedback": {
    title: `Share feedback — ${APP_NAME}`,
    description: "Tell the Bank Statement Scanner team what's working and what isn't. Every response is read.",
  },
  "/scanner": {
    title: `Process document — ${APP_NAME}`,
    description: "Upload a bank statement, invoice, phone bill or other PDF and export clean rows to Excel or CSV.",
  },
  "/dashboard": {
    title: `Your jobs — ${APP_NAME}`,
    description: "View and manage your past statement processing jobs.",
  },
  "/settings": {
    title: `Account settings — ${APP_NAME}`,
    description: "Manage your account settings and preferences.",
  },  "/subscribe": {
    title: `Monthly plan checkout — ${APP_NAME}`,
    description: "Subscribe to the Monthly plan.",
  },
  "/welcome": {
    title: `Welcome — ${APP_NAME}`,
    description: "Finish setting up your account.",
  },
};

/**
 * Get meta for a path. Handles /scanner/:jobId by returning scanner meta,
 * /blog and /blog/:slug from blog post metadata.
 */
export function getMetaForPath(pathname) {
  if (ROUTE_META[pathname]) return ROUTE_META[pathname];
  if (pathname.startsWith("/scanner/")) return ROUTE_META["/scanner"];
  if (pathname === "/blog") return BLOG_INDEX_META;
  if (pathname.startsWith("/blog/")) {
    const slug = pathname.slice("/blog/".length).split("/")[0];
    const post = slug ? getPostBySlug(slug) : null;
    if (post) {
      return {
        title: `${post.title} | ${APP_NAME} Blog`,
        description: post.excerpt,
        image: post.image,
        type: "article",
        publishedTime: post.date,
      };
    }
  }
  return ROUTE_META["/"] ?? { title: APP_NAME, description: defaultDescription };
}

/**
 * Marketing landing page. The app's own "/" redirects to /scanner, so brand
 * links must leave the SPA and load the Astro site instead.
 */
export const LANDING_URL =
  (typeof import.meta.env.VITE_PUBLIC_SITE_URL === "string" &&
  import.meta.env.VITE_PUBLIC_SITE_URL
    ? import.meta.env.VITE_PUBLIC_SITE_URL.replace(/\/$/, "")
    : "https://bankstatementscanner.com") + "/";

/**
 * Build full canonical URL for the current path.
 */
export function getCanonicalUrl(pathname) {
  const siteUrl =
    typeof import.meta.env.VITE_PUBLIC_SITE_URL === "string" &&
    import.meta.env.VITE_PUBLIC_SITE_URL
      ? import.meta.env.VITE_PUBLIC_SITE_URL.replace(/\/$/, "")
      : typeof window !== "undefined"
        ? window.location.origin
        : "";
  return siteUrl ? `${siteUrl}${pathname}` : "";
}
