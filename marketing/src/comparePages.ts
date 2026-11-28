// Comparison pages, listed on /compare and the landing page.
import { competitors, type CompareCategory } from './competitors';

export interface ComparePageLink {
  href: string;
  title: string;
  body: string;
  category: CompareCategory;
  /** Shown in the landing page's "How we compare" list. */
  featured?: boolean;
}

export const compareCategories: CompareCategory[] = [
  'Statement converters',
  'Accounting data capture',
  'Document AI & parsers',
  'Desktop & PDF tools',
  'General AI',
];

const FEATURED = new Set(['moneythumb-alternative', 'dext-alternative']);

export const comparePages: ComparePageLink[] = [
  {
    href: '/compare/docuclipper-alternative',
    title: 'Bank Statement Scanner vs DocuClipper',
    body: 'A free first month and $10 for 150 pages with no annual contract, and when DocuClipper is the better fit.',
    category: 'Statement converters',
    featured: true,
  },
  {
    href: '/compare/chatgpt-for-bank-statements',
    title: 'Bank Statement Scanner vs ChatGPT',
    body: 'Can ChatGPT convert bank statements to Excel? Where it goes wrong and how to check it.',
    category: 'General AI',
    featured: true,
  },
  {
    href: '/compare/claude-for-bank-statements',
    title: 'Bank Statement Scanner vs Claude',
    body: 'Can Claude convert bank statements to Excel? Where it goes wrong and how to check it.',
    category: 'General AI',
  },
  {
    href: '/compare/gemini-for-bank-statements',
    title: 'Bank Statement Scanner vs Gemini',
    body: 'Can Gemini convert bank statements to Excel? Where it goes wrong and how to check it.',
    category: 'General AI',
  },
  {
    href: '/compare/copilot-for-bank-statements',
    title: 'Bank Statement Scanner vs Copilot',
    body: 'Can Copilot convert bank statements to Excel? Where it goes wrong and how to check it.',
    category: 'General AI',
  },
  ...competitors.map((c) => ({
    href: `/compare/${c.slug}`,
    title: `Bank Statement Scanner vs ${c.themName}`,
    body: c.card,
    category: c.category,
    featured: FEATURED.has(c.slug),
  })),
];
