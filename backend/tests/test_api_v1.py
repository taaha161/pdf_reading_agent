"""Public v1 API: scans with an API key, polling, idempotency, export, usage, 402 top-up."""
import base64
import io
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

import api_v1
from auth import Caller, get_api_or_session_user
from main import app
from services import scan_jobs

TX = [{"date": "2024-01-01", "description": "Coffee", "amount": "4.50", "type": "debit", "category": "Other"}]
FUTURE = datetime(2099, 1, 1, tzinfo=timezone.utc)
BILLING = {"free_pages": 25, "free_expires_at": FUTURE, "plan_pages": 0, "pack_pages": 0}


def _pdf(pages: int = 1) -> bytes:
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=200, height=200)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


@pytest.fixture
def mocks():
    scan_jobs.clear_all()
    api_v1.clear_idempotency()
    with patch("main.verify_recaptcha", AsyncMock(return_value=False)) as recaptcha, patch(
        "main.extract_text_from_pdf", return_value="1/1/24,Coffee,4.50"
    ), patch("main.extract_and_categorize", return_value=(TX, "USD")), patch("main.notify_scan"), patch(
        "main.ensure_free_grant", return_value=dict(BILLING)
    ), patch("main.get_billing", return_value=dict(BILLING)), patch(
        "main.deduct_pages", return_value={**BILLING, "free_pages": 24}
    ) as deduct, patch("main.insert_usage_log") as usage_log, patch("main.set_job") as set_job, patch(
        "main.get_auth_user", return_value=None
    ), patch("main.limiter.enabled", False):
        yield {"recaptcha": recaptcha, "deduct": deduct, "usage_log": usage_log, "set_job": set_job}


@pytest.fixture
def api(mocks):
    app.dependency_overrides[get_api_or_session_user] = lambda: Caller(user_id="u-1", via_api_key=True)
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()


def _upload(api, wait=10, headers=None, **data):
    return api.post(
        f"/v1/scans?wait={wait}",
        files={"file": ("s.pdf", _pdf(), "application/pdf")},
        data=data,
        headers=headers or {},
    )


def test_api_key_scan_skips_recaptcha_and_returns_result(api, mocks):
    r = _upload(api)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "done"
    assert body["result"]["transactions"][0]["description"] == "Coffee"
    assert body["result"]["job_id"] == body["scan_id"]  # scan id == saved job id
    mocks["recaptcha"].assert_not_called()
    mocks["deduct"].assert_called_once_with("u-1", 1)
    assert mocks["usage_log"].call_args.kwargs["source"] == "api"


def test_without_wait_returns_202_then_poll(api):
    r = _upload(api, wait=0)
    assert r.status_code in (200, 202)
    scan_id = r.json()["scan_id"]
    done = api.get(f"/v1/scans/{scan_id}?wait=10").json()
    assert done["status"] == "done"


def test_idempotency_key_never_charges_twice(api, mocks):
    h = {"Idempotency-Key": "abc-1"}
    first = _upload(api, headers=h).json()
    second = _upload(api, headers=h).json()
    assert first["scan_id"] == second["scan_id"]
    assert mocks["deduct"].call_count == 1


def test_finished_scan_read_from_db_after_memory_expiry(api):
    scan_id = _upload(api).json()["scan_id"]
    scan_jobs.clear_all()
    job = {"id": scan_id, "transactions": TX, "currency": "USD", "statement_meta": None}
    with patch("main.get_job", return_value=job) as get_job:
        body = api.get(f"/v1/scans/{scan_id}").json()
    get_job.assert_called_once_with(scan_id, "u-1")
    assert body["status"] == "done" and body["result"]["transactions"][0]["amount"] == "4.50"


def test_incognito_scan_gone_after_expiry(api):
    scan_id = _upload(api).json()["scan_id"]
    scan_jobs.clear_all()
    with patch("main.get_job", return_value={"id": scan_id, "transactions": [], "data_status": "incognito"}):
        r = api.get(f"/v1/scans/{scan_id}")
    assert r.status_code == 410


def test_other_users_scan_is_404(api):
    scan_id = _upload(api).json()["scan_id"]
    app.dependency_overrides[get_api_or_session_user] = lambda: Caller(user_id="u-2", via_api_key=True)
    assert api.get(f"/v1/scans/{scan_id}").status_code == 404


def test_export_csv_and_quickbooks(api):
    scan_id = _upload(api).json()["scan_id"]
    r = api.get(f"/v1/scans/{scan_id}/export?format=csv")
    assert r.status_code == 200 and "Coffee" in r.text
    r = api.get(f"/v1/scans/{scan_id}/export?format=quickbooks")
    assert r.status_code == 200 and "Coffee" in r.text


def test_json_scan_with_base64(api):
    b64 = base64.b64encode(_pdf()).decode()
    r = api.post("/v1/scans/json?wait=10", json={"file_base64": b64, "mode": "fast"})
    assert r.status_code == 200 and r.json()["status"] == "done"


def test_json_scan_with_url(api):
    with patch("main.fetch_pdf", AsyncMock(return_value=(_pdf(), "jan.pdf"))) as fetch:
        r = api.post("/v1/scans/json?wait=10", json={"url": "https://example.com/jan.pdf"})
    assert r.status_code == 200
    fetch.assert_awaited_once()


@pytest.mark.parametrize("body", [{}, {"url": "https://x/a.pdf", "file_base64": "AAAA"}])
def test_json_scan_needs_exactly_one_source(api, body):
    assert api.post("/v1/scans/json", json=body).status_code == 422


def test_bad_base64_is_400(api):
    assert api.post("/v1/scans/json", json={"file_base64": "not base64!!"}).status_code == 400


def test_out_of_pages_returns_402_with_top_up_url(api):
    with patch("main.ensure_free_grant", return_value={**BILLING, "free_pages": 0}):
        r = _upload(api)
    assert r.status_code == 402
    detail = r.json()["detail"]
    assert detail["code"] == "INSUFFICIENT_CREDITS" and detail["top_up_url"].endswith("/settings#billing")


def test_usage(api):
    body = api.get("/v1/usage").json()
    assert body["pages_remaining"] == 25 and "top_up_url" in body


def test_requires_auth(mocks):
    with TestClient(app) as c:
        assert c.get("/v1/usage").status_code == 401
        assert c.post("/v1/scans", files={"file": ("s.pdf", _pdf(), "application/pdf")}).status_code == 401


def test_openapi_lists_only_v1(mocks):
    with TestClient(app) as c:
        spec = c.get("/v1/openapi.json").json()
    assert spec["paths"] and all(p.startswith("/v1/") for p in spec["paths"])
    assert "apiKey" in spec["components"]["securitySchemes"]
