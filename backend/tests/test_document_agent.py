"""General document extraction: schema pass, chunked row pass, normalisation, grounding, totals."""
import json
import re

import pytest
from google.genai.types import FinishReason

from services import document_agent as da

PHONE_BILL = """# Telstra Mobile Bill

Account number: 3344 5566 77
Billing period: 1 Nov 2026 - 30 Nov 2026
Total calls charged: $3.70

| Date | Time | Number called | Duration | Cost |
|---|---|---|---|---|
| 03/11/2026 | 2:22 PM | 0412 345 678 | 4:12 | $1.20 |
| 13/11/2026 | 09:05 | 0298 765 432 | 0:45 | $0.50 |
| 14/11/2026 | 23:59 | 1300 555 000 | 1:02:03 | $2.00 |
"""

SCHEMA = {
    "doc_type": "phone_bill",
    "title": "Telstra mobile bill, Nov 2026",
    "currency": "AUD",
    "fields": [
        {"name": "Account number", "value": "3344 5566 77", "type": "text"},
        {"name": "Total calls charged", "value": "$3.70", "type": "money"},
    ],
    "tables": [{
        "name": "Calls",
        "columns": [
            {"key": "date", "label": "Date", "type": "date"},
            {"key": "time", "label": "Time", "type": "time"},
            {"key": "number", "label": "Number called", "type": "phone"},
            {"key": "duration", "label": "Duration", "type": "duration"},
            {"key": "cost", "label": "Cost", "type": "money"},
        ],
    }],
}


def _rows_in(text: str) -> list[dict]:
    rows = []
    for m in re.finditer(r"^\| (\d\d/\d\d/\d{4}) \| ([^|]+) \| ([^|]+) \| ([^|]+) \| ([^|]+) \|", text, re.M):
        rows.append({"date": m[1], "time": m[2].strip(), "number": m[3].strip(), "duration": m[4].strip(), "cost": m[5].strip()})
    return rows


@pytest.fixture
def fake_model(monkeypatch):
    state = {"schema": SCHEMA, "calls": [], "edit_rows": None}

    def fake(client, system, content, max_tokens, thinking=None):
        state["calls"].append(system[:30])
        if system.startswith("You read MARKDOWN"):
            return json.dumps(state["schema"]), FinishReason.STOP
        rows = _rows_in(content)
        if state["edit_rows"]:
            rows = state["edit_rows"](rows)
        return json.dumps({"1": rows}), FinishReason.STOP

    monkeypatch.setattr(da, "_generate", fake)
    monkeypatch.setattr(da, "_get_client", lambda: object())
    return state


def test_phone_bill_rows_are_typed_and_normalised(fake_model):
    doc = da.extract_document(PHONE_BILL, "phone_bill")
    assert doc["doc_type"] == "phone_bill" and doc["currency"] == "AUD"
    [table] = doc["tables"]
    assert [r["date"] for r in table["rows"]] == ["2026-11-03", "2026-11-13", "2026-11-14"]  # day first (13/11)
    assert [r["time"] for r in table["rows"]] == ["14:22", "09:05", "23:59"]
    assert [r["duration"] for r in table["rows"]] == ["00:04:12", "00:00:45", "01:02:03"]
    assert [r["cost"] for r in table["rows"]] == ["1.20", "0.50", "2.00"]
    assert not any(da.FLAGS_KEY in r for r in table["rows"])
    fields = {f["name"]: f for f in doc["fields"]}
    assert fields["Total calls charged"]["value"] == "3.70"
    assert fields["Account number"]["value"] == "3344 5566 77"


def test_totals_check_matches_rows(fake_model):
    doc = da.extract_document(PHONE_BILL, "phone_bill")
    [check] = doc["checks"]
    assert check["status"] == "pass" and check["actual"] == 3.70 and check["expected"] == 3.70


def test_invented_value_is_flagged_not_dropped(fake_model):
    def tamper(rows):
        if rows:
            rows[0]["cost"] = "$9.99"  # not in the document
        return rows

    fake_model["edit_rows"] = tamper
    doc = da.extract_document(PHONE_BILL, "phone_bill")
    row = doc["tables"][0]["rows"][0]
    assert row["cost"] == "9.99"
    assert row[da.FLAGS_KEY] == {"cost": da.FLAG_UNVERIFIED}
    assert doc["checks"][0]["status"] == "differs"


def test_unparseable_value_kept_as_printed_and_flagged(fake_model):
    def tamper(rows):
        rows[1]["date"] = "sometime"
        return rows

    fake_model["edit_rows"] = tamper
    doc = da.extract_document(PHONE_BILL, "phone_bill")
    row = doc["tables"][0]["rows"][1]
    assert row["date"] == "sometime" and row[da.FLAGS_KEY]["date"] == da.FLAG_UNREADABLE


def test_rows_from_every_chunk_in_order(fake_model, monkeypatch):
    monkeypatch.setattr(da, "CHUNK_CHARS", 400)
    lines = "".join(f"| {d:02d}/11/2026 | 10:00 | 0412 000 {d:03d} | 1:00 | $1.00 |\n" for d in range(1, 29))
    text = PHONE_BILL.split("| 03/11")[0] + lines
    doc = da.extract_document(text, "phone_bill")
    dates = [r["date"] for r in doc["tables"][0]["rows"]]
    assert dates == [f"2026-11-{d:02d}" for d in range(1, 29)]


def test_truncated_chunk_is_split_and_retried(fake_model, monkeypatch):
    real = da._generate
    seen = []

    def truncating(client, system, content, max_tokens, thinking=None):
        if not system.startswith("You read MARKDOWN") and len(_rows_in(content)) > 10:
            seen.append(len(_rows_in(content)))
            return '{"1": [{"date": "01/1', FinishReason.MAX_TOKENS
        return real(client, system, content, max_tokens, thinking)

    monkeypatch.setattr(da, "_generate", truncating)
    monkeypatch.setattr(da, "EXTRACTION_MIN_SPLIT_CHARS", 100)
    lines = "".join(f"| {d:02d}/11/2026 | 10:00 | 0412 000 {d:03d} | 1:00 | $1.00 |\n" for d in range(1, 29))
    doc = da.extract_document("# Bill\n\n" + lines, "phone_bill")
    assert seen  # at least one oversized chunk was retried in halves
    assert len(doc["tables"][0]["rows"]) == 28


def test_bad_schema_twice_raises(monkeypatch):
    monkeypatch.setattr(da, "_generate", lambda *a, **k: ("not json", FinishReason.STOP))
    monkeypatch.setattr(da, "_get_client", lambda: object())
    with pytest.raises(da.DocumentExtractionError):
        da.extract_document("some text", "auto")


def test_schema_cleaning_makes_unique_keys_and_known_types():
    schema = da._clean_schema(
        {"doc_type": "weird", "tables": [{"name": "T", "columns": [
            {"key": "Amount ($)", "label": "Amount", "type": "currency"},
            {"key": "amount", "label": "Amount 2", "type": "money"},
            {"label": "_hidden", "type": "date"},
        ]}], "fields": [{"name": "", "value": "x"}], "currency": "dollars"},
        "auto",
    )
    cols = schema["tables"][0]["columns"]
    assert [c["key"] for c in cols] == ["amount", "amount_2", "hidden"]
    assert [c["type"] for c in cols] == ["text", "money", "date"]
    assert schema["doc_type"] == "auto" and schema["fields"] == [] and schema["currency"] is None


@pytest.mark.parametrize("raw,dayfirst,expected", [
    ("2026-11-03", True, "2026-11-03"),
    ("03/11/2026", True, "2026-11-03"),
    ("03/11/2026", False, "2026-03-11"),
    ("13/11/26", False, "2026-11-13"),  # can only be day first
    ("3 Nov 2026", False, "2026-11-03"),
    ("Tue, 3rd November 2026", True, "2026-11-03"),
    ("November 3, 2026", True, "2026-11-03"),
    ("03-Nov-26", True, "2026-11-03"),
])
def test_dates(raw, dayfirst, expected):
    d, _ = da._parse_date(raw, dayfirst, 2026)
    assert d.isoformat() == expected


def test_date_without_year_uses_document_year():
    d, _ = da._parse_date("3 Nov", True, 2025)
    assert d.isoformat() == "2025-11-03"


@pytest.mark.parametrize("raw,expected", [
    ("4:12", "00:04:12"), ("1:02:03", "01:02:03"), ("75:30", "01:15:30"),
    ("4m 12s", "00:04:12"), ("1 hr 5 min", "01:05:00"), ("252", "00:04:12"), ("abc", None),
])
def test_durations(raw, expected):
    assert da._parse_duration(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    ("2:22 PM", "14:22"), ("12:05 am", "00:05"), ("23:59:01", "23:59:01"), ("25:00", None),
])
def test_times(raw, expected):
    assert da._parse_time(raw) == expected


@pytest.mark.parametrize("raw,style,expected", [
    ("$1,234.50", "comma_groups", "1234.50"),
    ("Rp 1.500.000,00", "dot_groups", "1500000.00"),
    ("(12.00)", "comma_groups", "-12.00"),
    ("-3.10", "comma_groups", "-3.10"),
    ("5.00 CR", "comma_groups", "-5.00"),
    ("n/a", "comma_groups", None),
])
def test_numbers(raw, style, expected):
    assert da._parse_number(raw, style) == expected


def test_split_text_keeps_paragraphs_whole():
    entries = [f"**{d} March 2026** Went to the shop at {d}pm. Saw John.\n\n" for d in range(1, 40)]
    text = "".join(entries)
    chunks = da._split_text(text, 300)
    assert "".join(chunks) == text
    assert all(c.startswith("**") for c in chunks)
