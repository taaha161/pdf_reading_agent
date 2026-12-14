"""Read any document (invoice, phone bill, toll record, diary...) into fields + typed tables.

The bank statement pipeline (statement_agent) is built around transactions. Everything else goes
through here, in two Gemini passes over the Datalab markdown:

1. Schema pass: one call on a sample of the text decides the document type, title, currency, the
   header fields (account number, totals...) and the tables with their columns and column types.
2. Row pass: the text is cut into chunks and each chunk's rows are read in parallel against that
   fixed schema, so every chunk produces the same columns.

Then, in code (no model): cells are normalised by column type (ISO dates, plain numbers,
HH:MM:SS durations) and each number, date or phone value is checked against the source text.
Cells that don't parse or can't be found in the source are flagged for review, never dropped.
"""
from __future__ import annotations

import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime
from typing import Any, Callable

from google import genai
from google.genai.types import GenerateContentConfig, ThinkingConfig, ThinkingLevel

from services.currency_hint import correct_dollar_currency
from services.document_presets import PRESETS
from services.number_format import detect_style, normalize_number
from services.statement_agent import (
    EXTRACTION_MAX_OUTPUT_TOKENS,
    EXTRACTION_MAX_PARALLEL,
    EXTRACTION_MIN_SPLIT_CHARS,
    _extract_json_block,
    _get_client,
    _is_truncated,
    _split_in_half,
    _split_into_chunks,
)

logger = logging.getLogger("document_agent")

DOCUMENT_MODEL = "gemini-3.1-flash-lite-preview"
CHUNK_CHARS = 20000
# The schema pass sees the start (header fields, first table) and the end (totals) of the text.
SCHEMA_HEAD_CHARS = 16000
SCHEMA_TAIL_CHARS = 4000
MAX_TABLES = 8
MAX_COLUMNS = 16
MAX_FIELDS = 40

COLUMN_TYPES = ("text", "number", "money", "date", "datetime", "time", "duration", "phone")
# Types whose values must be findable in the source text (by their digits).
GROUNDED_TYPES = ("number", "money", "date", "datetime", "time", "duration", "phone")

FLAG_UNREADABLE = "unreadable"  # value doesn't parse as its column type; kept as printed
FLAG_UNVERIFIED = "unverified"  # its digits aren't in the source text: possibly misread
FLAGS_KEY = "_flags"


class DocumentExtractionError(Exception):
    """The schema pass returned nothing usable."""


# --- Model calls ---------------------------------------------------------------------------


def _generate(client: genai.Client, system: str, content: str, max_tokens: int, thinking=ThinkingLevel.MINIMAL) -> tuple[str, Any]:
    """One JSON-mode Gemini call. Returns (text, finish_reason)."""
    response = client.models.generate_content(
        model=DOCUMENT_MODEL,
        contents=content,
        config=GenerateContentConfig(
            system_instruction=system,
            temperature=1.0,
            max_output_tokens=max_tokens,
            response_mime_type="application/json",
            thinking_config=ThinkingConfig(thinking_level=thinking),
        ),
    )
    candidates = getattr(response, "candidates", None) or []
    reason = getattr(candidates[0], "finish_reason", None) if candidates else None
    return (response.text or "").strip(), reason


def _parse_json(text: str) -> Any:
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        try:
            return json.loads(_extract_json_block(text or ""))
        except (json.JSONDecodeError, TypeError):
            return None


# --- Schema pass ---------------------------------------------------------------------------

_SCHEMA_SYSTEM = """You read MARKDOWN converted from a PDF document and describe its structure as JSON.
The document is NOT necessarily a bank statement: it may be an invoice, receipt, phone bill, call log, toll statement, utility bill, diary, log book or anything else.

Return ONE JSON object:
{
  "doc_type": "<one of: invoice, phone_bill, toll_record, utility_bill, diary, auto>",
  "title": "<short human title, e.g. 'Telstra mobile bill, Nov 2026'>",
  "currency": "<ISO code like USD, AUD, GBP, or null when no money appears>",
  "fields": [{"name": "<label as printed, e.g. Account number>", "value": "<copied exactly as printed>", "type": "<column type>"}],
  "tables": [{"name": "<short name, e.g. Call details>", "columns": [{"key": "<snake_case>", "label": "<header>", "type": "<column type>"}]}]
}

Column types: text, number, money, date, datetime, time, duration, phone.
- Use datetime when one cell holds both a date and a time; if the document prints them in separate columns, keep separate date and time columns.
- money = an amount of currency; number = any other quantity (counts, kWh, MB, minutes as a plain number).
- duration = elapsed time like 4:12, 00:04:12, 4m 12s.
- phone = a telephone number.
Fields are the one-off values outside the repeating rows (names, account numbers, period, totals). Include every total and amount due. At most %d fields.
Tables are the repeating rows. Merge tables that continue across pages into one. Use the same column set for rows that share one layout; make a separate table only when the layout really differs. At most %d tables, %d columns each. Free-text documents (diaries, logs, letters) get one table with one row per dated entry.
Do not invent fields or columns that the document does not print.""" % (MAX_FIELDS, MAX_TABLES, MAX_COLUMNS)


def _schema_sample(text: str) -> str:
    if len(text) <= SCHEMA_HEAD_CHARS + SCHEMA_TAIL_CHARS:
        return text
    return text[:SCHEMA_HEAD_CHARS] + "\n\n[... middle of document omitted ...]\n\n" + text[-SCHEMA_TAIL_CHARS:]


def _key(raw: Any, i: int, seen: set[str]) -> str:
    k = re.sub(r"[^a-z0-9]+", "_", str(raw or "").lower()).strip("_")[:40] or f"col_{i + 1}"
    if k.startswith("_"):
        k = "c" + k
    base, n = k, 2
    while k in seen:
        k, n = f"{base}_{n}", n + 1
    seen.add(k)
    return k


def _type(raw: Any) -> str:
    t = str(raw or "").strip().lower()
    return t if t in COLUMN_TYPES else "text"


def _clean_schema(raw: Any, requested: str) -> dict:
    """Validate the model's schema: known types, unique snake_case keys, sane limits."""
    if not isinstance(raw, dict):
        raise DocumentExtractionError("schema pass returned no JSON object")
    doc_type = str(raw.get("doc_type") or "").strip().lower()
    if requested != "auto":
        doc_type = requested
    elif doc_type not in PRESETS:
        doc_type = "auto"
    tables = []
    for t in (raw.get("tables") or [])[:MAX_TABLES]:
        if not isinstance(t, dict):
            continue
        seen: set[str] = set()
        cols = []
        for i, c in enumerate((t.get("columns") or [])[:MAX_COLUMNS]):
            if not isinstance(c, dict):
                continue
            label = str(c.get("label") or c.get("key") or f"Column {i + 1}").strip()[:80]
            cols.append({"key": _key(c.get("key") or label, i, seen), "label": label, "type": _type(c.get("type"))})
        if cols:
            tables.append({"name": str(t.get("name") or f"Table {len(tables) + 1}").strip()[:80], "columns": cols})
    fields = []
    for f in (raw.get("fields") or [])[:MAX_FIELDS]:
        if isinstance(f, dict) and str(f.get("name") or "").strip() and str(f.get("value") or "").strip():
            fields.append({"name": str(f["name"]).strip()[:120], "value": str(f["value"]).strip()[:2000], "type": _type(f.get("type"))})
    currency = str(raw.get("currency") or "").strip().upper() or None
    if currency in ("NULL", "NONE", "UNKNOWN") or (currency and not re.fullmatch(r"[A-Z]{3}", currency)):
        currency = None
    return {
        "doc_type": doc_type,
        "title": str(raw.get("title") or "").strip()[:200],
        "currency": currency,
        "fields": fields,
        "tables": tables,
    }


def _read_schema(client: genai.Client, text: str, doc_type: str) -> dict:
    preset = PRESETS.get(doc_type) or PRESETS["auto"]
    content = (
        f"The user says this document is: {preset['label']}.\nGuidance: {preset['hint']}\n\n"
        f"Document markdown:\n\n{_schema_sample(text)}"
    )
    last_error: Exception | None = None
    for attempt in (1, 2):
        out, _reason = _generate(client, _SCHEMA_SYSTEM, content, 16384, ThinkingLevel.LOW)
        try:
            return _clean_schema(_parse_json(out), doc_type)
        except DocumentExtractionError as e:
            last_error = e
            logger.warning("document schema pass attempt %d unusable: %s", attempt, e)
    raise DocumentExtractionError(str(last_error))


# --- Row pass ------------------------------------------------------------------------------


def _rows_system(schema: dict) -> str:
    lines = []
    for i, t in enumerate(schema["tables"], start=1):
        cols = ", ".join(f'"{c["key"]}" ({c["label"]}, {c["type"]})' for c in t["columns"])
        lines.append(f'Table "{i}" = {t["name"]}: {cols}')
    return (
        "You copy rows out of a document's MARKDOWN into fixed tables. The tables and their columns are:\n"
        + "\n".join(lines)
        + "\n\nReturn ONE JSON object whose keys are the table numbers above (as strings) and whose values are arrays of "
        "row objects using exactly those column keys. Example: {\"1\": [{...}, {...}], \"2\": []}.\n"
        "Rules:\n"
        "- Output EVERY row in this part of the document, in document order. Rows that look identical are separate rows: keep them all.\n"
        "- Copy each value exactly as printed (same digits, separators, date format, spelling). Never calculate, convert, translate or summarise.\n"
        "- Text columns holding written entries (notes, diary text, descriptions) are copied verbatim and in full: "
        "whole sentences exactly as written, never shortened, summarised or paraphrased.\n"
        "- Use \"\" for a cell the row does not have. Never guess.\n"
        "- Skip header rows, page headers/footers, subtotal and total lines (those are fields, not rows).\n"
        "- A row cut by a page break continues on the next page: join it into one row.\n"
        "- If this part holds none of these rows, return an object with empty arrays.\n"
        f"Guidance for this kind of document: {(PRESETS.get(schema['doc_type']) or PRESETS['auto'])['hint']}"
    )


def _split_text(text: str, size: int) -> list[str]:
    """Chunks of at most ~size chars, cut between paragraphs when possible (keeps diary entries and
    table rows whole), falling back to line boundaries inside an oversized paragraph."""
    units: list[str] = []
    for para in re.split(r"(?<=\n\n)", text):
        units.extend(_split_into_chunks(para, size) if len(para) > size else [para])
    chunks: list[str] = []
    current, n = [], 0
    for u in units:
        if current and n + len(u) > size:
            chunks.append("".join(current))
            current, n = [], 0
        current.append(u)
        n += len(u)
    if current:
        chunks.append("".join(current))
    return [c for c in chunks if c.strip()]


def _rows_from(parsed: Any, n_tables: int) -> list[list[dict]] | None:
    if not isinstance(parsed, dict):
        return None
    out: list[list[dict]] = []
    for i in range(1, n_tables + 1):
        rows = parsed.get(str(i), [])
        out.append([r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else [])
    return out


def _extract_rows_chunk(client: genai.Client, system: str, text: str, n_tables: int) -> list[list[dict]]:
    """Rows of every table in one chunk. Truncated/unparseable output: split the chunk and retry."""
    out, reason = _generate(client, system, f"Document part:\n\n{text}", EXTRACTION_MAX_OUTPUT_TOKENS)
    rows = _rows_from(_parse_json(out), n_tables)
    if rows is not None and not _is_truncated(reason):
        return rows
    halves = _split_in_half(text) if len(text) >= EXTRACTION_MIN_SPLIT_CHARS else [text]
    if len(halves) == 2:
        logger.warning("document rows: chunk of %d chars truncated/unparseable (%s); splitting", len(text), reason)
        a, b = (_extract_rows_chunk(client, system, h, n_tables) for h in halves)
        return [x + y for x, y in zip(a, b)]
    logger.warning("document rows: chunk of %d chars could not be split further; salvaging", len(text))
    return rows or [[] for _ in range(n_tables)]


# --- Normalisation -------------------------------------------------------------------------

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_MONTH_RE = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_TIME_RE = re.compile(r"(\d{1,2})[:.](\d{2})(?:[:.](\d{2}))?\s*([ap]\.?m\.?)?", re.I)


def _year(y: str | None, default_year: int | None) -> int | None:
    if not y:
        return default_year
    yi = int(y)
    return yi + 2000 if yi < 100 else yi


def _parse_date(text: str, dayfirst: bool, default_year: int | None) -> tuple[date | None, str]:
    """(date, rest of the string). Handles ISO, numeric d/m/y or m/d/y, and month names."""
    s = text.strip()
    m = re.match(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    if m:
        y, mo, d = int(m[1]), int(m[2]), int(m[3])
        return _safe_date(y, mo, d), s[m.end():]
    m = re.match(r"(\d{1,2})[-/.](\d{1,2})(?:[-/.](\d{2,4}))?(?!\d)", s)
    if m:
        a, b = int(m[1]), int(m[2])
        d, mo = (a, b) if dayfirst else (b, a)
        if mo > 12 and d <= 12:
            d, mo = mo, d
        return _safe_date(_year(m[3], default_year), mo, d), s[m.end():]
    m = re.match(r"(?:[a-z]+,?\s+)?(\d{1,2})(?:st|nd|rd|th)?[\s\-/]+" + _MONTH_RE + r"(?:[\s\-/,]+(\d{2,4}))?", s, re.I)
    if m:
        return _safe_date(_year(m[3], default_year), _MONTHS[m[2][:3].lower()], int(m[1])), s[m.end():]
    m = re.match(r"(?:[a-z]+,?\s+)?" + _MONTH_RE + r"\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?", s, re.I)
    if m:
        return _safe_date(_year(m[3], default_year), _MONTHS[m[1][:3].lower()], int(m[2])), s[m.end():]
    return None, s


def _safe_date(y: int | None, mo: int, d: int) -> date | None:
    if y is None:
        return None
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def _parse_time(text: str) -> str | None:
    m = _TIME_RE.search(text or "")
    if not m:
        # "6pm", "11 a.m." (an hour with am/pm; a bare "6" stays unreadable: morning or evening?)
        h = re.search(r"\b(\d{1,2})\s*([ap])\.?m\b\.?", text or "", re.I)
        if not h or not 1 <= int(h[1]) <= 12:
            return None
        hour = int(h[1]) % 12 + (12 if h[2].lower() == "p" else 0)
        return f"{hour:02d}:00"
    h, mi, sec, ampm = int(m[1]), int(m[2]), m[3], (m[4] or "").lower().replace(".", "")
    if ampm == "pm" and h < 12:
        h += 12
    elif ampm == "am" and h == 12:
        h = 0
    if h > 23 or mi > 59 or (sec and int(sec) > 59):
        return None
    return f"{h:02d}:{mi:02d}" + (f":{int(sec):02d}" if sec else "")


def _parse_duration(text: str) -> str | None:
    s = (text or "").strip().lower()
    m = re.fullmatch(r"(?:(\d+):)?(\d{1,2}):(\d{2})", s)
    if m:
        h, mi, sec = int(m[1] or 0), int(m[2]), int(m[3])
        if m[1] is None and mi >= 60:  # "75:30" = 75 min 30 s
            h, mi = divmod(mi, 60)
        return f"{h:02d}:{mi:02d}:{sec:02d}"
    parts = re.findall(r"(\d+(?:\.\d+)?)\s*(h|hr|hrs|hours?|m|min|mins|minutes?|s|sec|secs|seconds?)\b", s)
    if parts and re.fullmatch(r"[\d.\shrminutesco,]+", s):
        total = 0.0
        for v, unit in parts:
            total += float(v) * (3600 if unit.startswith("h") else 60 if unit.startswith("m") else 1)
        t = int(round(total))
        return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"
    if re.fullmatch(r"\d+", s):  # a bare number of seconds
        t = int(s)
        return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"
    return None


_NUM_TOKEN = re.compile(r"\d[\d.,\s]*\d|\d")


def _parse_number(text: str, style: str) -> str | None:
    s = (text or "").strip()
    m = _NUM_TOKEN.search(s)
    if not m:
        return None
    plain = normalize_number(m.group(0), style)
    plain = plain.replace(" ", "")
    if not re.fullmatch(r"\d+(\.\d+)?", plain):
        return None
    # "-12.50", "12.50-", "(12.50)" and a trailing "CR" (a credit on a bill) are negative.
    negative = "-" in s[: m.start()] or s.endswith("-") or (s.startswith("(") and s.endswith(")")) \
        or bool(re.search(r"\bcr\.?$", s, re.I))
    return f"-{plain}" if negative else plain


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text or "")


# Text cells at least this long are checked against the source (shorter ones are labels/names).
TEXT_GROUNDING_MIN_CHARS = 25


def _plain_text(text: str) -> str:
    t = re.sub(r"[*_`\\#>|]", " ", (text or "").lower())
    t = re.sub(r"[\u2018\u2019]", "'", t)
    t = re.sub(r"[\u201c\u201d]", '"', t)
    return re.sub(r"\s+", " ", t).strip()


def _dayfirst(values: list[str], currency: str | None) -> bool:
    """Decide d/m vs m/d for a set of numeric dates: any value that can only read one way wins."""
    first_big = second_big = 0
    for v in values:
        m = re.match(r"\s*(\d{1,2})[-/.](\d{1,2})(?:[-/.]\d{2,4})?(?!\d)", v or "")
        if m:
            a, b = int(m[1]), int(m[2])
            first_big += a > 12
            second_big += b > 12
    if first_big != second_big:
        return first_big > second_big
    # Nothing settles it: month first for US dollars (or no currency, most users are in the US), else day first.
    return (currency or "USD").upper() != "USD"


def _default_year(text: str) -> int | None:
    years = re.findall(r"\b(19[89]\d|20\d{2})\b", text or "")
    if not years:
        return None
    return int(max(set(years), key=years.count))


class _Normaliser:
    def __init__(self, source: str, currency: str | None, values_by_type: dict[str, list[str]]):
        self.style = detect_style(values_by_type.get("money", []) + values_by_type.get("number", []), currency)
        dated = values_by_type.get("date", []) + values_by_type.get("datetime", [])
        self.dayfirst = _dayfirst(dated, currency)
        self.default_year = _default_year(source)
        self.line_digits = [d for d in (_digits(line) for line in source.splitlines()) if d]
        self.plain_source = _plain_text(source)

    def grounded(self, value: str) -> bool:
        d = _digits(value)
        if len(d) < 2:
            return True
        return any(d in line for line in self.line_digits)

    def text_grounded(self, value: str) -> bool:
        """Long text (diary entries, descriptions) must be copied, not paraphrased: it has to appear
        in the source, ignoring case, spacing, markdown markers and a page break inside it."""
        t = _plain_text(value)
        if len(t) < TEXT_GROUNDING_MIN_CHARS:
            return True
        return t in self.plain_source

    def cell(self, value: Any, ctype: str) -> tuple[str, str | None]:
        """(normalised value, flag or None)."""
        raw = re.sub(r"\s+", " ", str(value if value is not None else "")).strip()
        if not raw:
            return raw, None
        if ctype == "text":
            return raw, (None if self.text_grounded(raw) else FLAG_UNVERIFIED)
        if ctype in ("money", "number"):
            out = _parse_number(raw, self.style)
        elif ctype == "date":
            d, _rest = _parse_date(raw, self.dayfirst, self.default_year)
            out = d.isoformat() if d else None
        elif ctype == "datetime":
            d, rest = _parse_date(raw, self.dayfirst, self.default_year)
            t = _parse_time(rest) if d else None
            out = (f"{d.isoformat()} {t}" if t else d.isoformat()) if d else None
        elif ctype == "time":
            out = _parse_time(raw)
        elif ctype == "duration":
            out = _parse_duration(raw)
        else:  # phone
            out = raw
        if out is None:
            return raw, FLAG_UNREADABLE
        if ctype in GROUNDED_TYPES and not self.grounded(raw):
            return out, FLAG_UNVERIFIED
        return out, None


def _normalise(document: dict, source: str) -> dict:
    values_by_type: dict[str, list[str]] = {}
    for t in document["tables"]:
        for c in t["columns"]:
            values_by_type.setdefault(c["type"], []).extend(str(r.get(c["key"]) or "") for r in t["rows"])
    for f in document["fields"]:
        values_by_type.setdefault(f["type"], []).append(f["value"])
    norm = _Normaliser(source, document.get("currency"), values_by_type)

    for f in document["fields"]:
        f["value"], flag = norm.cell(f["value"], f["type"])
        if flag:
            f["flag"] = flag
    for t in document["tables"]:
        rows = []
        for r in t["rows"]:
            row: dict[str, Any] = {}
            flags: dict[str, str] = {}
            for c in t["columns"]:
                row[c["key"]], flag = norm.cell(r.get(c["key"]), c["type"])
                if flag:
                    flags[c["key"]] = flag
            if not any(str(v).strip() for v in row.values()):
                continue  # model returned an all-blank row
            if flags:
                row[FLAGS_KEY] = flags
            rows.append(row)
        t["rows"] = rows
    return document


# --- Totals check --------------------------------------------------------------------------

_TOTAL_FIELD = re.compile(r"\b(total|amount due|balance due|grand total|amount payable)\b", re.I)
_SUM_COLUMN = re.compile(r"(amount|cost|charge|total|price|fee|value)", re.I)
_NOT_SUM_COLUMN = re.compile(r"(unit|rate|each|per )", re.I)


def _to_float(v: Any) -> float | None:
    try:
        return float(str(v))
    except (TypeError, ValueError):
        return None


def totals_checks(document: dict) -> list[dict]:
    """Compare each table's money column sum against the document's printed totals.

    A bill's total often includes charges outside the itemised table (plan fees, tax), so a
    difference is reported as information, not an error."""
    totals = []
    for f in document.get("fields") or []:
        if f.get("type") == "money" and _TOTAL_FIELD.search(f.get("name") or "") and not re.search(r"\bsub", f["name"], re.I):
            v = _to_float(f.get("value"))
            if v is not None:
                totals.append((f["name"], v))
    subtotals = [
        (f["name"], _to_float(f.get("value")))
        for f in document.get("fields") or []
        if f.get("type") == "money" and re.search(r"sub\s*-?total", f.get("name") or "", re.I) and _to_float(f.get("value")) is not None
    ]
    if not totals and not subtotals:
        return []
    candidates = subtotals + totals
    picked = []  # (table, column, sum)
    for t in document.get("tables") or []:
        col = next(
            (c for c in t["columns"] if c["type"] == "money" and _SUM_COLUMN.search(c["label"] + " " + c["key"])
             and not _NOT_SUM_COLUMN.search(c["label"])),
            None,
        )
        if col is None:
            col = next((c for c in t["columns"] if c["type"] == "money" and not _NOT_SUM_COLUMN.search(c["label"])), None)
        if col is None or not t["rows"]:
            continue
        picked.append((t, col, round(sum(_to_float(r.get(col["key"])) or 0.0 for r in t["rows"]), 2)))

    def matching(actual: float):
        return next(((n, v) for n, v in candidates if abs(v - actual) < 0.005), None)

    def check(table: str, column: str, actual: float) -> dict:
        match = matching(actual)
        name, expected = match or (totals or subtotals)[0]
        return {"table": table, "column": column, "field": name, "expected": expected, "actual": actual,
                "status": "pass" if match else "differs"}

    checks = [check(t["name"], col["label"], actual) for t, col, actual in picked]
    # Charges split over several tables (calls, SMS, data) often add up to one printed total together.
    if len(picked) > 1 and not any(c["status"] == "pass" for c in checks):
        together = round(sum(a for _, _, a in picked), 2)
        if matching(together):
            return [check("All tables", " + ".join(dict.fromkeys(col["label"] for _, col, _ in picked)), together)]
    return checks


# --- Entry point ---------------------------------------------------------------------------


def row_count(document: dict | None) -> int:
    return sum(len(t.get("rows") or []) for t in (document or {}).get("tables") or [])


def extract_document(
    raw_text: str,
    doc_type: str = "auto",
    on_chunk: Callable[[int, int], None] | None = None,
) -> dict:
    """Read a non-statement document. Returns
    {doc_type, title, currency, fields: [...], tables: [{name, columns, rows}], checks: [...]}."""
    text = (raw_text or "").strip()
    t0 = time.perf_counter()
    client = _get_client()
    doc_type = doc_type if doc_type in PRESETS else "auto"

    schema = _read_schema(client, text, doc_type)
    logger.info(
        "extract_document: schema doc_type=%s tables=%s fields=%d (%.2f s)",
        schema["doc_type"], [len(t["columns"]) for t in schema["tables"]], len(schema["fields"]), time.perf_counter() - t0,
    )
    tables = [{**t, "rows": []} for t in schema["tables"]]
    if tables:
        system = _rows_system(schema)
        chunks = _split_text(text, CHUNK_CHARS)
        results: list[list[list[dict]] | None] = [None] * len(chunks)
        if on_chunk:
            on_chunk(1, len(chunks))
        done = 0
        with ThreadPoolExecutor(max_workers=min(EXTRACTION_MAX_PARALLEL, len(chunks))) as pool:
            futures = {pool.submit(_extract_rows_chunk, client, system, c, len(tables)): i for i, c in enumerate(chunks)}
            for fut in as_completed(futures):
                results[futures[fut]] = fut.result()
                done += 1
                if on_chunk and done < len(chunks):
                    on_chunk(done + 1, len(chunks))
        for per_chunk in results:
            for i, rows in enumerate(per_chunk or []):
                tables[i]["rows"].extend(rows)

    currency = correct_dollar_currency(schema["currency"], text) if schema["currency"] else None
    document = {
        "doc_type": schema["doc_type"],
        "title": schema["title"],
        "currency": currency,
        "fields": schema["fields"],
        "tables": tables,
    }
    document = _normalise(document, text)
    document["checks"] = totals_checks(document)
    logger.info(
        "extract_document: done, %d rows in %d tables (%.2f s)", row_count(document), len(tables), time.perf_counter() - t0
    )
    return document
