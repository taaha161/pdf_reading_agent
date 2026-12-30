import { defineCollection, z } from 'astro:content';
import { glob } from 'astro/loaders';

const blog = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/blog' }),
  schema: z.object({
    title: z.string(),
    /** Short, keyword-focused <title> tag; distinct from the on-page h1 (title). */
    seoTitle: z.string().optional(),
    excerpt: z.string(),
    date: z.coerce.date(),
    /** Last meaningful content change; drives dateModified and sitemap lastmod. */
    updated: z.coerce.date().optional(),
    category: z.string(),
    readTime: z.string(),
    image: z.string(),
    /** Primary keyword (set by the generator; one post per keyword). */
    keyword: z.string().optional(),
    /** SEO keyword tags for the post; optional so hand-written posts stay valid. */
    tags: z.array(z.string()).optional(),
    /** Show the upload box under the title. For posts where the searcher wants to convert a file now. */
    converter: z.boolean().optional(),
  }),
});

/**
 * One SEO landing page per bank (/convert/<slug>). All bank-specific facts live
 * in frontmatter so every page carries unique, sourced content rather than a
 * name swapped into a template. Keep claims hedged unless a source is official.
 */
const banks = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/banks' }),
  schema: z.object({
    name: z.string(),
    /** Short form used in running copy ("Chase", "BofA"). */
    shortName: z.string(),
    /** URL segment under /convert, e.g. "chase-bank-statement-to-excel". */
    slug: z.string(),
    seoTitle: z.string(),
    description: z.string(),
    country: z.enum(['US', 'PK', 'UK']),
    /** Statement types this page covers, e.g. ["Checking", "Savings", "Credit card"]. */
    statementTypes: z.array(z.string()),
    intro: z.string(),
    /** Why the bank's own export isn't enough (date-window limits etc.). */
    exportLimits: z.string(),
    downloadSteps: z.array(z.string()),
    layoutNotes: z.array(z.object({ title: z.string(), body: z.string() })),
    faqs: z.array(z.object({ q: z.string(), a: z.string() })),
    sources: z.array(z.object({ label: z.string(), url: z.string().url() })),
    /** Optional blog post slug covering the bank in more depth. */
    relatedPost: z.string().optional(),
    /** Optional rows for the PDF → spreadsheet visual; generic rows are used when absent. */
    demoRows: z
      .array(z.object({ date: z.string(), desc: z.string(), cat: z.string(), tone: z.string(), amt: z.string() }))
      .optional(),
    /** Optional first-hand numbers from statements of this bank converted on the site (only when n >= 5). */
    usage: z
      .object({ statements: z.number(), medianRows: z.number(), maxRows: z.number(), since: z.string() })
      .optional(),
    /**
     * Focused pages drop the shared template sections (three steps, assistant, long balance-check copy,
     * full bank list) so most of the page is specific to this bank. Pages without it keep the full template.
     */
    focused: z.boolean().optional(),
    /** Every way to get data out of this bank, compared. Rendered as a table. */
    exportOptions: z
      .array(
        z.object({
          option: z.string(),
          formats: z.string(),
          range: z.string(),
          matchesStatement: z.string(),
        }),
      )
      .optional(),
    /** Columns in the bank's own export, and what to watch for when using it. */
    exportColumns: z
      .object({ label: z.string(), columns: z.array(z.string()), notes: z.array(z.string()) })
      .optional(),
    /** Bank-specific deep sections. */
    guide: z.array(z.object({ heading: z.string(), paragraphs: z.array(z.string()) })).optional(),
    /** Which option fits which job. */
    whichToUse: z.array(z.object({ task: z.string(), use: z.string() })).optional(),
    /** Slugs (file ids) of related banks to link instead of the full list. */
    relatedBanks: z.array(z.string()).optional(),
    reviewed: z.coerce.date(),
  }),
});

export const collections = { blog, banks };
