"""Downloads for general documents (see document_agent): Excel, CSV, JSON, and a combined timeline.

Excel: a "Details" sheet with the document's fields and checks, then one sheet per table. Typed
cells are real numbers/dates so they sort and sum. Cells flagged for review are highlighted
yellow with a note.

CSV: one table per file; a document with several tables downloads as a zip of CSVs.

Timeline (several documents): every row that has a date, from every document, sorted by time,
naming the document and section it came from. Built for lining up phone records, toll records,
diaries and the like against each other.
"""
from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from datetime import datetime
from typing import Any

import xlsxwriter

from services.document_agent import FLAG_UNREADABLE, FLAGS_KEY

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ZIP_MIME = "application/zip"
CSV_MIME = "text/csv; charset=utf-8"
JSON_MIME = "application/json"

TIMELINE_SHEET = "Combined timeline"
DETAILS_SHEET = "Details"
_SHEET_BAD = re.compile(r"[\[\]:*?/\\]")
_NUMERIC = re.compile(r"^-?\d+(\.\d+)?$")
_FLAG_NOTES = {
    FLAG_UNREADABLE: "Couldn't read this as a {type}; copied as printed. Please check it.",
    "unverified": "This value wasn't found in the original document. Please check it.",
}


# --- Helpers -------------------------------------------------------------------------------


def _safe_text(value: Any) -> str:
    """Neutralise text a spreadsheet would run as a formula (numbers like -12.50 are left alone)."""
    text = "" if value is None else str(value)
    if _NUMERIC.match(text):
        return text
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _slug(name: str, fallback: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", name or "").strip("-").lower()[:60]
    return s or fallback


def filename_base(document: dict, fallback: str = "document") -> str:
    return _slug(document.get("title") or "", fallback)


def _parse_dt(value: str) -> datetime | None:
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except (TypeError, ValueError):
            continue
    return None


def _sheet_names(names: list[str], taken: set[str]) -> list[str]:
    out = []
    for name in names:
        base = _SHEET_BAD.sub(" ", name or "").strip().strip("'") or "Table"
        candidate, n = base[:31], 2
        while candidate.lower() in taken:
            suffix = f" ({n})"
            candidate, n = base[: 31 - len(suffix)] + suffix, n + 1
        taken.add(candidate.lower())
        out.append(candidate)
    return out


class _Book:
    def __init__(self):
        self.out = io.BytesIO()
        self.wb = xlsxwriter.Workbook(
            self.out,
            {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False, "strings_to_numbers": False},
        )
        add = self.wb.add_format
        self.header = add({"bold": True, "font_color": "#FFFFFF", "bg_color": "#2563EB", "valign": "vcenter"})
        self.bold = add({"bold": True})
        self.formats = {
            "money": add({"num_format": "#,##0.00"}),
            "number": add({"num_format": "General"}),
            "date": add({"num_format": "yyyy-mm-dd"}),
            "datetime": add({"num_format": "yyyy-mm-dd hh:mm"}),
            "wrap": add({"text_wrap": True, "valign": "top"}),
        }
        self.flagged = {
            k: add({**({"num_format": f.num_format} if getattr(f, "num_format", None) else {}), "bg_color": "#FEF3C7"})
            for k, f in self.formats.items()
        }
        self.flagged["text"] = add({"bg_color": "#FEF3C7"})

    def cell(self, ws, r: int, c: int, value: Any, ctype: str, flag: str | None = None) -> None:
        text = "" if value is None else str(value)
        fmts = self.flagged if flag else self.formats
        if ctype in ("money", "number") and _NUMERIC.match(text) and flag != FLAG_UNREADABLE:
            ws.write_number(r, c, float(text), fmts["money" if ctype == "money" else "number"])
        elif ctype in ("date", "datetime") and flag != FLAG_UNREADABLE and (dt := _parse_dt(text)):
            ws.write_datetime(r, c, dt, fmts["datetime" if len(text) > 10 else "date"])
        elif flag:
            ws.write_string(r, c, text, self.flagged["text"])
        else:
            ws.write_string(r, c, text)
        if flag:
            ws.write_comment(r, c, _FLAG_NOTES.get(flag, "Please check this value.").format(type=ctype))

    def close(self) -> bytes:
        self.wb.close()
        return self.out.getvalue()


def _width(ctype: str, label: str) -> int:
    base = {"text": 30, "money": 14, "number": 12, "date": 12, "datetime": 17, "time": 10, "duration": 11, "phone": 18}
    return max(base.get(ctype, 16), min(len(label) + 2, 40))


def _write_table(book: _Book, ws, table: dict) -> None:
    cols = table.get("columns") or []
    for c, col in enumerate(cols):
        ws.write_string(0, c, col["label"], book.header)
        ws.set_column(c, c, _width(col["type"], col["label"]))
    for r, row in enumerate(table.get("rows") or [], start=1):
        flags = row.get(FLAGS_KEY) or {}
        for c, col in enumerate(cols):
            book.cell(ws, r, c, row.get(col["key"]), col["type"], flags.get(col["key"]))
    if cols:
        ws.freeze_panes(1, 0)
        ws.autofilter(0, 0, max(1, len(table.get("rows") or [])), len(cols) - 1)


def _write_details(book: _Book, ws, document: dict, name: str | None = None) -> None:
    ws.set_column(0, 0, 32)
    ws.set_column(1, 1, 48)
    r = 0
    for label, value in (("Document", name), ("Title", document.get("title")), ("Type", document.get("doc_type")),
                         ("Currency", document.get("currency"))):
        if value:
            ws.write_string(r, 0, label, book.bold)
            ws.write_string(r, 1, _safe_text(value))
            r += 1
    fields = document.get("fields") or []
    if fields:
        r += 1
        ws.write_string(r, 0, "Field", book.header)
        ws.write_string(r, 1, "Value", book.header)
        for f in fields:
            r += 1
            ws.write_string(r, 0, f.get("name") or "")
            book.cell(ws, r, 1, f.get("value"), f.get("type") or "text", f.get("flag"))
    checks = document.get("checks") or []
    if checks:
        r += 2
        for c, label in enumerate(("Check", "Rows add up to", "Document says", "Result")):
            ws.write_string(r, c, label, book.header)
        ws.set_column(2, 3, 16)
        for chk in checks:
            r += 1
            ws.write_string(r, 0, f"{chk['table']}: {chk['column']} vs {chk['field']}")
            ws.write_number(r, 1, chk["actual"], book.formats["money"])
            ws.write_number(r, 2, chk["expected"], book.formats["money"])
            ws.write_string(r, 3, "Matches" if chk["status"] == "pass" else "Differs")


# --- Single document -----------------------------------------------------------------------


def document_to_xlsx(document: dict) -> bytes:
    book = _Book()
    taken = {DETAILS_SHEET.lower()}
    _write_details(book, book.wb.add_worksheet(DETAILS_SHEET), document)
    tables = document.get("tables") or []
    for name, table in zip(_sheet_names([t.get("name") or "" for t in tables], taken), tables):
        _write_table(book, book.wb.add_worksheet(name), table)
    # Open on the first table: that's what people came for.
    if tables:
        book.wb.worksheets()[1].activate()
    return book.close()


def table_to_csv(table: dict) -> str:
    out = io.StringIO()
    w = csv.writer(out)
    cols = table.get("columns") or []
    w.writerow([c["label"] for c in cols])
    for row in table.get("rows") or []:
        w.writerow([_safe_text(row.get(c["key"])) for c in cols])
    return out.getvalue()


def fields_to_csv(document: dict) -> str:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Field", "Value"])
    for f in document.get("fields") or []:
        w.writerow([_safe_text(f.get("name")), _safe_text(f.get("value"))])
    return out.getvalue()


def document_to_csv(document: dict) -> tuple[bytes, str, str]:
    """(content, file extension, media type). One table → a CSV; several (or fields only) → a zip."""
    tables = [t for t in document.get("tables") or [] if t.get("columns")]
    if len(tables) == 1 and not document.get("fields"):
        return table_to_csv(tables[0]).encode("utf-8"), "csv", CSV_MIME
    # Otherwise a zip; fields get their own file so each table CSV stays importable.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        names: set[str] = set()
        for i, t in enumerate(tables, start=1):
            name = _slug(t.get("name") or "", f"table-{i}")
            while name in names:
                name += f"-{i}"
            names.add(name)
            z.writestr(f"{name}.csv", table_to_csv(t))
        if document.get("fields"):
            z.writestr("details.csv", fields_to_csv(document))
    return buf.getvalue(), "zip", ZIP_MIME


def document_to_json(document: dict) -> bytes:
    return json.dumps(document, ensure_ascii=False, indent=2).encode("utf-8")


# --- Combined timeline ---------------------------------------------------------------------


def _timestamp(table: dict, row: dict) -> str:
    """The row's moment as 'YYYY-MM-DD[ HH:MM[:SS]]', or '' when the table has no readable date."""
    cols = table.get("columns") or []
    flags = row.get(FLAGS_KEY) or {}

    def ok(col):
        v = str(row.get(col["key"]) or "")
        return v if v and flags.get(col["key"]) != FLAG_UNREADABLE else ""

    for col in cols:
        if col["type"] == "datetime" and ok(col):
            return ok(col)
    date_col = next((c for c in cols if c["type"] == "date" and ok(c)), None)
    if not date_col:
        return ""
    time_col = next((c for c in cols if c["type"] == "time" and ok(c)), None)
    return f"{ok(date_col)} {ok(time_col)}" if time_col else ok(date_col)


def _details(table: dict, row: dict) -> str:
    parts = []
    for col in table.get("columns") or []:
        if col["type"] in ("date", "datetime", "time"):
            continue
        v = str(row.get(col["key"]) or "").strip()
        if v:
            parts.append(f"{col['label']}: {v}")
    return " · ".join(parts)


def timeline_rows(documents: list[tuple[str, dict]]) -> list[dict]:
    """[{timestamp, document, section, details, flagged}] for every dated row, oldest first."""
    rows = []
    order = 0
    for name, doc in documents:
        for table in doc.get("tables") or []:
            for row in table.get("rows") or []:
                ts = _timestamp(table, row)
                if not ts:
                    continue
                rows.append({
                    "timestamp": ts,
                    "document": name,
                    "doc_type": doc.get("doc_type") or "",
                    "section": table.get("name") or "",
                    "details": _details(table, row),
                    "flagged": bool(row.get(FLAGS_KEY)),
                    "_order": order,
                })
                order += 1
    rows.sort(key=lambda r: (r["timestamp"], r["_order"]))
    for r in rows:
        r.pop("_order")
    return rows


_TIMELINE_COLUMNS = [
    {"key": "timestamp", "label": "Date/time", "type": "datetime"},
    {"key": "document", "label": "Document", "type": "text"},
    {"key": "section", "label": "Section", "type": "text"},
    {"key": "details", "label": "Details", "type": "text"},
]


def timeline_table(documents: list[tuple[str, dict]]) -> dict:
    rows = []
    for r in timeline_rows(documents):
        row = {k: r[k] for k in ("timestamp", "document", "section", "details")}
        if r["flagged"]:
            row[FLAGS_KEY] = {"details": "unverified"}
        rows.append(row)
    return {"name": TIMELINE_SHEET, "columns": _TIMELINE_COLUMNS, "rows": rows}


def documents_to_xlsx(documents: list[tuple[str, dict]]) -> bytes:
    """Combined timeline first, then each document's details and tables."""
    book = _Book()
    taken = {TIMELINE_SHEET.lower()}
    ws = book.wb.add_worksheet(TIMELINE_SHEET)
    _write_table(book, ws, timeline_table(documents))
    ws.set_column(3, 3, 80)
    for name, doc in documents:
        base = re.sub(r"\.pdf$", "", name, flags=re.I)
        tables = doc.get("tables") or []
        sheet_labels = [f"{base} - details"] + [f"{base} - {t.get('name') or 'table'}" for t in tables]
        names = _sheet_names(sheet_labels, taken)
        _write_details(book, book.wb.add_worksheet(names[0]), doc, name)
        for sheet, table in zip(names[1:], tables):
            _write_table(book, book.wb.add_worksheet(sheet), table)
    return book.close()


def documents_to_csv(documents: list[tuple[str, dict]]) -> str:
    return table_to_csv(timeline_table(documents))
