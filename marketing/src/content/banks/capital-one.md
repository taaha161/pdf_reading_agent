---
name: "Capital One"
shortName: "Capital One"
slug: "capital-one-statement-to-excel"
seoTitle: "Capital One Statement to Excel or CSV: Card and 360 Exports Compared"
description: "Capital One card and 360 exports compared: CSV columns, how far back each goes, two dates per row, and when to convert the statement PDF to Excel or CSV."
country: "US"
statementTypes: ["Credit card", "360 Checking", "360 Savings"]
focused: true
intro: "Capital One gives credit cards and 360 bank accounts different exports, and neither matches a statement exactly. The card download has two dates per row and splits debits and credits into separate columns. The 360 website shows two years of activity, while statements go back seven. If you hold both, convert the statement PDFs and you get one set of columns for everything."
exportLimits: "For credit cards, the transaction download lives under Statements & documents and exports a date range you choose. Guides disagree on how far back it reaches: some cite about 90 days, others report longer ranges, so check the range picker on your account. For 360 accounts, Capital One says the website shows the past two years of activity, and statements include the past seven years. Anything older than two years has to come from the statement PDFs."
exportOptions:
  - option: "Credit card: Download transactions"
    formats: "CSV. Guides also mention QFX/OFX for Quicken."
    range: "Date range you choose. Reported limits vary from about 90 days to longer."
    matchesStatement: "Only if your dates match the billing cycle exactly"
  - option: "Credit card: Quicken yearly report"
    formats: "QFX"
    range: "One past year, per Quicken users"
    matchesStatement: "No. It covers a calendar year, not billing cycles."
  - option: "360 Checking or Savings: past transactions"
    formats: "On-screen list on the website and app"
    range: "Past two years"
    matchesStatement: "No balances per statement"
  - option: "Monthly statement PDF (card or 360)"
    formats: "PDF"
    range: "Up to seven years of history"
    matchesStatement: "Yes. It is the statement."
exportColumns:
  label: "What's in the Capital One card CSV, and what trips people up"
  columns: ["Transaction Date", "Posted Date", "Card No.", "Description", "Category", "Debit", "Credit"]
  notes:
    - "<strong>Two dates per row.</strong> Transaction Date is when you made the purchase. Posted Date is when it hit the account, and that's what decides which statement it falls on. Use the posted date to reconcile to a statement and the transaction date for expense reports."
    - "<strong>Debit and Credit are separate columns.</strong> QuickBooks Online accepts either a single signed Amount column or separate debit and credit columns, but Xero and most budgeting sheets want one signed amount. Merge them with <code>=Credit-Debit</code> (or the reverse, depending on the tool) before importing."
    - "<strong>Card No. holds the last four digits</strong>, so you can split charges by authorized user. It's the only per-card detail in the file."
    - "<strong>Capital One's Category isn't your chart of accounts.</strong> Labels like Dining or Merchandise are Capital One's. Recategorize before booking."
guide:
  - heading: "Credit card statements vs. 360 statements"
    paragraphs:
      - "A Capital One card statement opens with a summary of previous balance, payments, credits, transactions, fees, and interest, then lists activity in sections: payments and credits, then transactions, grouped by card when there are authorized users, then fees and interest. Each row shows both a transaction date and a post date, just like the CSV."
      - "A 360 Checking or Savings statement is a running account: transactions in date order between an opening and a closing balance. Card statements track what you owe, so a purchase increases the balance. 360 statements track what you have, so a debit decreases it. Converting both into one table with a credit or debit marker per row stops the signs from fighting each other when you combine them."
  - heading: "Getting more than two years of history"
    paragraphs:
      - "The 360 website's past-transactions list stops at two years. Capital One says statements include seven years of history, so for a loan application, an audit, or catch-up bookkeeping, download the monthly statement PDFs from the account's statements page and convert them in one batch. Each PDF covers one statement period, and the opening and closing balances let you confirm the months join up with no gaps."
whichToUse:
  - task: "Pull the last few weeks of card spending into a budget"
    use: "Download transactions as CSV from Statements & documents"
  - task: "Reconcile a card to its statement in QuickBooks or Xero"
    use: "Convert the statement PDF and export the import-ready QuickBooks or Xero CSV"
  - task: "Get 360 history older than two years"
    use: "Convert the monthly statement PDFs. They go back seven years."
  - task: "Combine a Capital One card and a 360 account in one sheet"
    use: "Convert both statement PDFs. They come out in the same columns."
  - task: "Split charges by authorized user"
    use: "Use the Card No. column in the card CSV, or the per-card groups on the statement PDF"
downloadSteps:
  - "Sign in at capitalone.com on a desktop browser and open the card or 360 account."
  - "For a card, open Statements & documents and choose the statement month to download the PDF. To use the CSV instead, choose Download transactions, then pick CSV and a date range."
  - "For 360 Checking or Savings, open the account's statements and download each month's PDF. On-screen activity only goes back two years."
  - "Upload the PDFs here and export to Excel, CSV, or an import-ready QuickBooks or Xero file."
layoutNotes:
  - title: "Authorized users"
    body: "Card statements group transactions by card when there are authorized users. Every row goes into one table. Use the statement's groups, or the Card No. column in the CSV, for per-user totals."
  - title: "Transaction date vs. post date"
    body: "Statements print both dates. Purchases near the closing date can be made in one cycle and posted in the next, which is the most common reason a CSV total and a statement total differ by a few rows."
  - title: "360 opening and closing balances"
    body: "They're left out of the rows, but they're used to check that credits minus debits accounts for the change in balance."
  - title: "One PDF per statement period"
    body: "A year of history is 12 PDFs per account. Upload them together and they convert in one batch."
faqs:
  - q: "How do I export Capital One transactions to Excel?"
    a: "For a credit card, sign in on a desktop browser, open Statements & documents, choose Download transactions, then pick CSV and a date range. The CSV opens in Excel, with separate Debit and Credit columns. For rows that match a statement exactly, or for 360 history older than two years, convert the statement PDFs here."
  - q: "How far back can I get Capital One transactions?"
    a: "Capital One says the 360 website shows two years of past transactions, and statements cover seven years. Guides give card CSV limits ranging from about 90 days to longer, so check the date picker. For anything the export won't reach, use the statement PDFs."
  - q: "Why are there two dates in my Capital One export?"
    a: "Transaction Date is when you made the purchase, and Posted Date is when it posted to your account. The posted date decides which statement a charge appears on."
  - q: "How do I combine the Debit and Credit columns into one amount?"
    a: "Add a column with =Credit-Debit for a signed amount, or flip it to suit your accounting tool. The QuickBooks and Xero exports here already use one signed amount."
  - q: "Does it work for both Capital One credit cards and 360 accounts?"
    a: "Yes. Both convert to the same date, description, amount, and credit or debit columns, so you can stack them in one sheet."
relatedBanks: ["american-express", "chase", "discover", "citi", "ally", "wells-fargo"]
relatedPost: "how-to-download-capital-one-statements"
sources:
  - label: "Capital One: Transaction history (official, two years online, seven years in statements)"
    url: "https://www.capitalone.com/support-center/bank/transaction-history/"
  - label: "Tiller: Export Capital One transactions (CSV columns and steps)"
    url: "https://tiller.com/export-capital-one-transactions/"
  - label: "Quicken Community: Downloading a year of Capital One card transactions"
    url: "https://community.quicken.com/discussion/7932039/can-i-download-all-2022-transactions-from-my-capital-one-credit-cards"
  - label: "Invoice Data Extraction: Capital One statement to Excel"
    url: "https://invoicedataextraction.com/blog/capital-one-statement-to-excel"
reviewed: 2026-12-30
---
