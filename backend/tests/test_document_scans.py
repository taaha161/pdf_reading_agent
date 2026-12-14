"""General document scans end to end through the API (model + storage mocked), plus downloads."""
import io
import json
import zipfile
from unittest.mock import AsyncMock, patch

import openpyxl
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from main import app, get_current_user, get_current_user_optional
from services import scan_jobs
from services.document_export import documents_to_xlsx, timeline_rows

PHONE = {
    "doc_type": "phone_bill",
    "title": "Telstra bill Nov 2026",
    "currency": "AUD",
    "fields": [{"name": "Total", "value": "3.20", "type": "money"}],
    "tables": [{
        "name": "Calls",
        "columns": [
            {"key": "date", "label": "Date", "type": "date"},
            {"key": "time", "label": "Time", "type": "time"},
            {"key": "number", "label": "Number", "type": "phone"},
            {"key": "cost", "label": "Cost", "type": "money"},
        ],
        "rows": [
            {"date": "2026-11-03", "time": "14:22", "number": "+61 412 345 678", "cost": "1.20"},
            {"date": "2026-11-01", "time": "09:00", "number": "0298 765 432", "cost": "2.00", "_flags": {"cost": "unverified"}},
        ],
    }],
    "checks": [{"table": "Calls", "column": "Cost", "field": "Total", "expected": 3.2, "actual": 3.2, "status": "pass"}],
}

TOLLS = {
    "doc_type": "toll_record",
    "title": "Linkt tolls",
    "currency": "AUD",
    "fields": [],
    "tables": [{
        "name": "Trips",
        "columns": [
            {"key": "when", "label": "Date/time", "type": "datetime"},
            {"key": "gantry", "label": "Toll point", "type": "text"},
            {"key": "amount", "label": "Amount", "type": "money"},
        ],
        "rows": [{"when": "2026-11-03 14:05", "gantry": "M2 Pennant Hills", "amount": "8.10"}],
    }],
    "checks": [],
}


def _pdf() -> bytes:
    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


@pytest.fixture
def guest():
    scan_jobs.clear_all()
    seen = {}

    def fake_extract(raw_text, doc_type, on_chunk=None):
        seen["doc_type"] = doc_type
        on_chunk(1, 1)
        return json.loads(json.dumps(PHONE))

    with patch("main.verify_recaptcha", AsyncMock(return_value=True)), patch(
        "main.extract_text_from_pdf", return_value="# Bill"
    ), patch("main.extract_document", side_effect=fake_extract), patch(
        "main.extract_and_categorize", side_effect=AssertionError("statement pipeline must not run")
    ), patch("main.notify_scan"), patch("main.sum_trial_pages_by_ip", return_value=0), patch(
        "main.record_trial_run"
    ), patch("main.limiter.enabled", False):
        with TestClient(app) as c:
            c.seen = seen
            yield c
    app.dependency_overrides.clear()


def _scan(client, **data):
    return client.post(
        "/api/scans",
        files={"file": ("bill.pdf", _pdf(), "application/pdf")},
        data={"recaptcha_token": "t", **data},
        headers={"cf-connecting-ip": "8.8.4.4"},
    )


def test_guest_document_scan_returns_document(guest):
    r = _scan(guest, doc_type="phone_bill")
    assert r.status_code == 202
    status = guest.get(f"/api/scans/{r.json()['scan_id']}").json()
    assert status["status"] == "done", status
    result = status["result"]
    assert result["doc_type"] == "phone_bill"
    assert result["transactions"] == []
    assert result["document"]["tables"][0]["rows"][1]["_flags"] == {"cost": "unverified"}
    assert result["trial_used"] == 1
    assert guest.seen["doc_type"] == "phone_bill"


def test_unknown_doc_type_falls_back_to_statement(guest):
    with patch("main.extract_and_categorize", return_value=([], "USD")), patch("main.extract_statement_meta", return_value=None):
        r = _scan(guest, doc_type="nonsense")
        status = guest.get(f"/api/scans/{r.json()['scan_id']}").json()
    assert status["status"] == "done"
    assert status["result"]["doc_type"] == "statement" and "doc_type" not in guest.seen


def test_signed_in_document_scan_is_billed_and_stored():
    scan_jobs.clear_all()
    app.dependency_overrides[get_current_user_optional] = lambda: "user-1"
    billing = {"free_pages": 25}
    with patch("main.verify_recaptcha", AsyncMock(return_value=True)), patch(
        "main.extract_text_from_pdf", return_value="# Bill"
    ), patch("main.extract_document", return_value=json.loads(json.dumps(PHONE))), patch("main.notify_scan"), patch(
        "main._load_billing", return_value=billing
    ), patch("main.pages_available", return_value=25), patch("main.deduct_pages", return_value=billing) as deduct, patch(
        "main.insert_usage_log"
    ), patch("main.set_job") as set_job, patch("main.get_auth_user", return_value=None), patch(
        "main._billing_fields", return_value={}
    ), patch("main.limiter.enabled", False):
        with TestClient(app) as c:
            r = _scan(c, doc_type="phone_bill", incognito_mode="false")
            status = c.get(f"/api/scans/{r.json()['scan_id']}").json()
    app.dependency_overrides.clear()
    assert status["status"] == "done", status
    deduct.assert_called_once_with("user-1", 1)
    kwargs = set_job.call_args.kwargs
    assert kwargs["doc_type"] == "phone_bill" and kwargs["document"]["title"] == "Telstra bill Nov 2026"


def test_job_detail_and_document_edit():
    app.dependency_overrides[get_current_user] = lambda: "user-1"
    job = {"id": "j", "transactions": [], "currency": "AUD", "doc_type": "phone_bill", "document": PHONE, "conversion_mode": "fast"}
    jid = "11111111-1111-1111-1111-111111111111"
    with patch("main.get_job", return_value=job), patch("main.update_job_document") as upd:
        with TestClient(app) as c:
            detail = c.get(f"/api/jobs/{jid}").json()
            edited = json.loads(json.dumps(PHONE))
            edited["tables"][0]["rows"][1] = {"date": "2026-11-01", "time": "09:00", "number": "0298 765 432", "cost": "2.50", "junk": "x"}
            r = c.put(f"/api/jobs/{jid}/document", json={"document": edited})
    app.dependency_overrides.clear()
    assert detail["doc_type"] == "phone_bill" and detail["reconciliation"] is None
    assert detail["document"]["title"] == "Telstra bill Nov 2026"
    assert r.status_code == 200
    saved = upd.call_args.args[2]
    assert saved["tables"][0]["rows"][1] == {"date": "2026-11-01", "time": "09:00", "number": "0298 765 432", "cost": "2.50"}


def test_document_edit_refused_for_statements():
    app.dependency_overrides[get_current_user] = lambda: "user-1"
    job = {"id": "j", "transactions": [], "doc_type": "statement", "document": None}
    with patch("main.get_job", return_value=job):
        with TestClient(app) as c:
            r = c.put("/api/jobs/11111111-1111-1111-1111-111111111111/document", json={"document": PHONE})
    app.dependency_overrides.clear()
    assert r.status_code == 400


def test_export_document_xlsx_csv_json():
    with patch("main.limiter.enabled", False), TestClient(app) as c:
        x = c.post("/api/export/document", json={"document": PHONE, "format": "xlsx"})
        z = c.post("/api/export/document", json={"document": PHONE, "format": "csv"})
        j = c.post("/api/export/document", json={"document": PHONE, "format": "json"})
    assert 'filename="telstra-bill-nov-2026.xlsx"' in x.headers["content-disposition"]
    wb = openpyxl.load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Details", "Calls"]
    calls = wb["Calls"]
    assert [c.value for c in calls[1]] == ["Date", "Time", "Number", "Cost"]
    assert calls["D2"].value == 1.2 and calls["A2"].value.year == 2026
    assert calls["C2"].value == "+61 412 345 678"  # text, not a formula
    assert calls["D3"].fill.fgColor.rgb.endswith("FEF3C7")  # flagged cell highlighted
    names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert sorted(names) == ["calls.csv", "details.csv"]
    calls_csv = zipfile.ZipFile(io.BytesIO(z.content)).read("calls.csv").decode()
    assert "'+61 412 345 678" in calls_csv  # neutralised for spreadsheet apps
    assert j.json()["title"] == "Telstra bill Nov 2026"


def test_timeline_merges_documents_in_time_order():
    rows = timeline_rows([("bill.pdf", PHONE), ("tolls.pdf", TOLLS)])
    assert [(r["timestamp"], r["document"]) for r in rows] == [
        ("2026-11-01 09:00", "bill.pdf"),
        ("2026-11-03 14:05", "tolls.pdf"),
        ("2026-11-03 14:22", "bill.pdf"),
    ]
    assert rows[0]["flagged"] is True
    assert "Toll point: M2 Pennant Hills" in rows[1]["details"]


def test_bulk_documents_export():
    wb = openpyxl.load_workbook(io.BytesIO(documents_to_xlsx([("bill.pdf", PHONE), ("tolls.pdf", TOLLS)])))
    assert wb.sheetnames[0] == "Combined timeline"
    assert "bill - Calls" in wb.sheetnames and "tolls - Trips" in wb.sheetnames
    with patch("main.limiter.enabled", False), TestClient(app) as c:
        r = c.post("/api/export/documents", json={"documents": [
            {"name": "bill.pdf", "document": PHONE}, {"name": "tolls.pdf", "document": TOLLS}], "format": "csv"})
    lines = r.text.strip().splitlines()
    assert lines[0] == "Date/time,Document,Section,Details" and len(lines) == 4


def test_decode_document_handles_psycopg2_parsed_jsonb():
    """psycopg2 hands back the JSONB string already parsed: the bare ciphertext, not JSON text."""
    import json as _json

    import store

    doc = {"title": "Bill", "fields": [], "tables": []}
    stored = store._encode_document(doc)          # JSON text written to the column
    parsed_by_driver = _json.loads(stored)        # what psycopg2 returns on read
    assert store._decode_document(parsed_by_driver) == doc
    assert store._decode_document(stored) == doc
    assert store._decode_document({"title": "x"}) == {"title": "x"}
    assert store._decode_document(None) is None
