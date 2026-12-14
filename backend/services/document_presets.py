"""Document types the general scanner knows, with hints for the model.

A preset is guidance, not a parser: the schema pass may rename, drop or add columns to fit the
actual document. "auto" lets the model decide everything.
"""

STATEMENT = "statement"  # bank/credit card statements: the transaction pipeline, not this one

PRESETS: dict[str, dict] = {
    "auto": {
        "label": "Other document (auto-detect)",
        "hint": "Work out what kind of document this is and which tables and fields it holds.",
    },
    "invoice": {
        "label": "Invoice or receipt",
        "hint": (
            "Fields: vendor/seller, customer, invoice or receipt number, issue date, due date, subtotal, tax, "
            "total, amount due. Table 'Line items': description, quantity (number), unit price (money), "
            "amount (money). Add tax rate or SKU columns only if printed."
        ),
    },
    "phone_bill": {
        "label": "Phone bill / call records",
        "hint": (
            "Fields: provider, account number, phone number(s) on the account, billing period, total due. "
            "Table 'Call and message details': date and time (one datetime column when both are printed), "
            "number called or calling (phone), direction (incoming/outgoing) if shown, type (call, SMS, MMS, data), "
            "duration (duration), data volume if shown, cost (money). Keep separate tables for separate "
            "sections only when their columns differ (e.g. calls vs data sessions)."
        ),
    },
    "toll_record": {
        "label": "Toll records",
        "hint": (
            "Fields: toll operator, account number, vehicle registration / tag number, statement period, total. "
            "Table 'Trips': date and time of passage (datetime), toll point / gantry / plaza (text), "
            "road or motorway, direction, vehicle class, tag or plate, amount (money)."
        ),
    },
    "utility_bill": {
        "label": "Utility bill",
        "hint": (
            "Fields: provider, account number, service address, billing period, meter readings, usage, total due, "
            "due date. Table 'Charges': description, quantity/usage (number), unit, rate (money), amount (money)."
        ),
    },
    "diary": {
        "label": "Diary, log or journal",
        "hint": (
            "Fields: owner/author, period covered. Table 'Entries': date, time (time, only when the text gives one), "
            "entry text (text), location and people mentioned (only when the text names them). An entry that describes "
            "several events at different times may be split into one row per event. The entry text column is copied "
            "VERBATIM: complete sentences exactly as written, never summarised, shortened, paraphrased or corrected, "
            "and every sentence of the diary must land in some row's entry text."
        ),
    },
}

DOC_TYPES = (STATEMENT, *PRESETS)


def normalize_doc_type(value: str | None) -> str:
    v = (value or STATEMENT).strip().lower()
    return v if v in DOC_TYPES else STATEMENT
