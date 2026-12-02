---
name: "Mercury"
shortName: "Mercury"
slug: "mercury-statement-to-excel"
seoTitle: "Convert Mercury Statements to Excel or CSV"
description: "Convert Mercury business checking and credit card statement PDFs to Excel or CSV. Built for bookkeepers and accountants who receive statements as PDFs."
country: "US"
statementTypes: ["Business checking", "Savings", "Credit card"]
intro: "If you have access to the Mercury account, the Transactions page can export to CSV or Excel directly, and you should use that. This page is for when you only have the statement PDFs, which is common for accountants, bookkeepers, lenders, and investors whose clients send monthly statements instead of a login."
exportLimits: "Mercury exports transactions from the Transactions page as .csv or .xlsx, including QuickBooks and NetSuite formats, and lets you download up to 100 statements at once as a .zip from Documents. Monthly statement PDFs list account details and all activity for the period. A third-party guide notes that Mercury's PDF statements split activity into separate tables by type and print amounts with currency symbols, which makes copying them by hand slow."
downloadSteps:
  - "Ask the account holder for the monthly statement PDFs, or download them from Mercury's Documents page."
  - "Upload the PDFs here. A batch of statements can be uploaded at once."
  - "Each statement is checked against its own balances."
  - "Export to CSV, Excel, QuickBooks, or Xero format."
layoutNotes:
  - title: "Activity split by type"
    body: "Statements can list deposits, card spending, and transfers in separate tables. They're merged into one list with signed amounts so you can sort by date."
  - title: "Currency symbols removed"
    body: "Amounts print as \"$1,234.56\" on the statement. They're exported as plain numbers that a spreadsheet can add up."
  - title: "Several accounts per company"
    body: "Mercury companies often have checking, savings, and treasury accounts, each with its own statement. Convert each one separately so balances check out per account."
  - title: "Card statements are separate"
    body: "Mercury credit card statements are their own documents. Payments to the card are credits, not spending."
faqs:
  - q: "Mercury already exports CSV. Why convert?"
    a: "If you can sign in, use Mercury's own export. Converting is for when you only have the PDFs, such as a client sending statements to their accountant or a lender reviewing a year of activity."
  - q: "Can I convert a year of Mercury statements at once?"
    a: "Yes. Bulk upload takes a batch of PDFs and exports them together, with each statement checked against its own balances."
  - q: "Does it work for Mercury credit card statements?"
    a: "Yes. Card statements convert the same way, with payments and refunds kept as credits."
  - q: "Is my statement data used for advertising?"
    a: "No. We don't sell or share your financial data for advertising. Incognito mode converts a statement without saving it."
sources:
  - label: "Mercury: Exporting transaction data"
    url: "https://support.mercury.com/hc/en-us/articles/28768700685844-Exporting-transaction-data"
  - label: "Mercury: Downloading monthly statements"
    url: "https://support.mercury.com/hc/en-us/articles/28768764276756-Downloading-monthly-statements"
  - label: "LedgerBridge: Mercury statement layout notes"
    url: "https://ledgerbridge-2ja.pages.dev/convert/mercury-business-banking"
reviewed: 2026-12-02
---
