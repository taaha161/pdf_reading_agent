"""Public v1 API for AI agents and scripts: scan bank statements with an API key.

Auth: Authorization: Bearer bsk_live_... (created in Account settings). A browser
session JWT works too. Scans spend the same pages as the web app.

The service functions (start_scan, wait_for_scan, scan_view, export_scan, usage)
are shared with the MCP server. They read helpers from `main` at call time
(`m.<name>`), so this module is imported at the bottom of main.py and tests can
patch `main.<name>` as usual.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import io
import os
import threading
import time
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field, model_validator
from starlette.datastructures import Headers

import main as m
from auth import Caller, get_api_or_session_user
from services import scan_jobs
from services.billing import _FRONTEND_URL

router = APIRouter(prefix="/v1", tags=["v1"])

ScanMode = Literal["fast", "balanced", "accurate"]
ExportFormatV1 = Literal["csv", "xlsx", "quickbooks", "xero"]

MAX_WAIT_SECONDS = 90  # stay under proxy timeouts (Cloudflare closes at 100 s)
_POLL_INTERVAL = 0.5
IDEMPOTENCY_TTL_SECONDS = 24 * 3600

_RATE_LIMIT_API_SCAN = os.environ.get("RATE_LIMIT_API_SCAN", "30/minute")
_RATE_LIMIT_API_READ = os.environ.get("RATE_LIMIT_API_READ", "300/minute")

_TOP_UP_URL = f"{_FRONTEND_URL}/settings#billing"


def _rate_key(request: Request) -> str:
    """Rate-limit per API key (hashed), falling back to the client IP."""
    auth = request.headers.get("authorization", "")
    if auth:
        return "k:" + hashlib.sha256(auth.encode()).hexdigest()[:24]
    return m._client_ip(request) or "unknown"


# --- Idempotency: a retried POST with the same key returns the first scan, never charges twice ---

_idem_lock = threading.Lock()
_idem: dict[tuple[str, str], tuple[str, float]] = {}


def _idem_get(user_id: str, key: str | None) -> str | None:
    if not key:
        return None
    now = time.monotonic()
    with _idem_lock:
        for k, (_, exp) in list(_idem.items()):
            if exp < now:
                del _idem[k]
        hit = _idem.get((user_id, key))
    return hit[0] if hit else None


def _idem_put(user_id: str, key: str | None, scan_id: str) -> None:
    if key:
        with _idem_lock:
            _idem[(user_id, key)] = (scan_id, time.monotonic() + IDEMPOTENCY_TTL_SECONDS)


def clear_idempotency() -> None:
    """Test helper."""
    with _idem_lock:
        _idem.clear()


# --- Errors ---

def _with_top_up(detail: Any) -> Any:
    """Out-of-pages errors carry a link the agent can hand to its human."""
    if isinstance(detail, dict):
        return {**detail, "top_up_url": _TOP_UP_URL}
    return {"detail": detail, "code": m.INSUFFICIENT_CREDITS_CODE, "top_up_url": _TOP_UP_URL}


def _api_error(e: HTTPException) -> HTTPException:
    if e.status_code == 402:
        return HTTPException(402, detail=_with_top_up(e.detail))
    return e


# --- Service functions (shared with the MCP server) ---

_running: set[asyncio.Future] = set()  # keep references so running scans aren't garbage-collected


def _upload(content: bytes, filename: str) -> UploadFile:
    return UploadFile(
        file=io.BytesIO(content),
        filename=filename or "statement.pdf",
        size=len(content),
        headers=Headers({"content-type": m.ALLOWED_CONTENT_TYPE}),
    )


async def fetch_remote_pdf(url: str, user_id: str) -> tuple[bytes, str]:
    """Download a PDF from a public link (direct, Google Drive, Dropbox)."""
    max_bytes = m._max_file_size(user_id)
    try:
        return await m.fetch_pdf(url, max_bytes)
    except m.RemotePdfTooLarge as e:
        raise m._file_too_large(e.size_bytes, e.max_bytes, user_id, "api-url", url[:200])
    except m.RemotePdfError as e:
        raise HTTPException(400, detail={"detail": str(e), "code": "PDF_URL_FETCH_FAILED"})


def decode_base64_pdf(data: str) -> bytes:
    if "," in data[:100] and data.lstrip().startswith("data:"):
        data = data.split(",", 1)[1]
    try:
        return base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(400, detail={"detail": "file_base64 is not valid base64.", "code": "INVALID_BASE64"})


async def start_scan(
    request: Request,
    user_id: str,
    file: UploadFile,
    *,
    mode: str = "fast",
    pdf_password: str | None = None,
    incognito: bool = False,
    source: str = "api",
    idempotency_key: str | None = None,
) -> scan_jobs.Scan:
    """Validate, charge-check and start a scan in a worker thread. Returns the running scan."""
    existing = _idem_get(user_id, idempotency_key)
    if existing:
        scan = scan_jobs.get_scan(existing)
        if scan is not None:
            return scan
        return scan_jobs.Scan(id=existing, user_id=user_id, status="done")  # finished + expired: read from DB
    try:
        req = await m._prepare_scan(
            request, file, "vision", "true" if incognito else "false", mode, pdf_password,
            None, user_id, skip_bot_check=True,
        )
    except HTTPException as e:
        raise _api_error(e)
    job_id = m.create_job_id()
    req.job_id = job_id
    req.source = source
    scan = scan_jobs.create_scan(user_id, scan_id=job_id)
    _idem_put(user_id, idempotency_key, scan.id)
    fut = asyncio.get_running_loop().run_in_executor(None, m._run_scan_job, scan.id, req)
    _running.add(fut)
    fut.add_done_callback(_running.discard)
    return scan


async def wait_for_scan(scan_id: str, user_id: str, timeout: float) -> dict:
    """Poll until the scan finishes or `timeout` seconds pass; returns scan_view()."""
    deadline = time.monotonic() + max(0.0, min(timeout, MAX_WAIT_SECONDS))
    while True:
        view = scan_view(scan_id, user_id)
        if view["status"] != "running" or time.monotonic() >= deadline:
            return view
        await asyncio.sleep(_POLL_INTERVAL)


def _result_from_job(job: dict) -> dict:
    summary = m._summary_by_category(job["transactions"])
    return {
        "job_id": str(job["id"]),
        "transactions": job["transactions"],
        "summary_by_category": [{"category": c, "total": t} for c, t in summary],
        "reconciliation": m._job_reconciliation(job),
        "currency": job.get("currency"),
        "data_status": job.get("data_status"),
    }


def scan_view(scan_id: str, user_id: str) -> dict:
    """Status + result of a scan. Live scans come from memory; finished ones from the saved job."""
    scan = scan_jobs.get_scan(scan_id)
    if scan is not None:
        if scan.user_id != user_id:
            raise HTTPException(404, "Scan not found")
        out = scan.public()
        if scan.status == "error" and scan.error and scan.error.get("status_code") == 402:
            out["error"] = {**scan.error, "detail": _with_top_up(scan.error.get("detail"))}
        return out
    job = m.get_job(scan_id, user_id) if _looks_like_uuid(scan_id) else None
    if not job:
        raise HTTPException(404, "Scan not found")
    if job.get("data_status"):
        raise HTTPException(
            410,
            detail={
                "detail": "This scan's data is no longer stored (incognito scan or deleted).",
                "code": "SCAN_DATA_GONE",
            },
        )
    return {"scan_id": scan_id, "status": "done", "stage": scan_jobs.STAGES[-1], "result": jsonable_encoder(_result_from_job(job))}


def _looks_like_uuid(value: str) -> bool:
    import uuid

    try:
        uuid.UUID(value)
        return True
    except ValueError:
        return False


def _finished_result(scan_id: str, user_id: str) -> dict:
    view = scan_view(scan_id, user_id)
    if view["status"] == "running":
        raise HTTPException(409, detail={"detail": "Scan is still running. Poll GET /v1/scans/{id}.", "code": "SCAN_RUNNING"})
    if view["status"] == "error":
        err = view.get("error") or {}
        raise HTTPException(err.get("status_code") or 422, detail=err.get("detail") or "Scan failed")
    return view["result"]


def export_scan(scan_id: str, user_id: str, fmt: str, include_categories: bool = True) -> tuple[bytes, str, str]:
    """(file bytes, filename, media type) for a finished scan."""
    result = _finished_result(scan_id, user_id)
    rows = [
        {k: t.get(k) for k in ("date", "description", "amount", "type", "category", "balance")}
        for t in result.get("transactions") or []
    ]
    return m._build_export(
        rows, fmt, include_categories, "transactions", False, result.get("reconciliation"), result.get("currency")
    )


def usage(user_id: str) -> dict:
    billing = m._load_billing(user_id)
    fields = m._billing_fields(billing)
    return {
        **jsonable_encoder(fields),
        "subscription_active": m._subscription_active(billing),
        "cost": "1 page per PDF page (fast/balanced), 2 per page in accurate mode",
        "top_up_url": _TOP_UP_URL,
    }


# --- REST endpoints ---

class ScanFromJsonRequest(BaseModel):
    """Scan a PDF given by public URL or as base64. Exactly one of url / file_base64."""
    url: Optional[str] = Field(None, max_length=2048, description="Public PDF link (direct, Google Drive or Dropbox share link)")
    file_base64: Optional[str] = Field(None, description="The PDF file, base64-encoded")
    filename: Optional[str] = Field(None, max_length=255)
    mode: ScanMode = "fast"
    pdf_password: Optional[str] = Field(None, max_length=256)
    incognito: bool = Field(False, description="Don't store the result after it expires from memory (~10 min)")

    @model_validator(mode="after")
    def _one_source(self):
        if bool(self.url) == bool(self.file_base64):
            raise ValueError("Send exactly one of url or file_base64.")
        return self


def _scan_response(scan: scan_jobs.Scan, view: dict | None = None) -> JSONResponse:
    body = view or {"scan_id": scan.id, "status": scan.status, "stage": scan.stage}
    code = 200 if body["status"] != "running" else 202
    return JSONResponse(jsonable_encoder(body), status_code=code)


async def _respond(request: Request, scan: scan_jobs.Scan, user_id: str, wait: int) -> JSONResponse:
    if wait > 0:
        return _scan_response(scan, await wait_for_scan(scan.id, user_id, wait))
    if scan.status != "running":
        return _scan_response(scan, scan_view(scan.id, user_id))
    return _scan_response(scan)


@router.post("/scans", status_code=202, summary="Scan a bank statement PDF (file upload)")
@m.limiter.limit(_RATE_LIMIT_API_SCAN, key_func=_rate_key)
async def create_scan_upload(
    request: Request,
    file: UploadFile = File(..., description="The bank statement PDF"),
    mode: ScanMode = Form("fast"),
    pdf_password: Optional[str] = Form(None),
    incognito: bool = Form(False),
    wait: int = Query(0, ge=0, le=MAX_WAIT_SECONDS, description="Seconds to wait for the result before returning"),
    idempotency_key: Optional[str] = Header(None, max_length=200),
    caller: Caller = Depends(get_api_or_session_user),
):
    """Start a scan. Returns 202 with `scan_id` (poll `GET /v1/scans/{scan_id}`), or 200 with
    the result if it finished within `wait` seconds. Costs 1 page per PDF page (2 in accurate mode)."""
    source = "api" if caller.via_api_key else "web"
    scan = await start_scan(
        request, caller.user_id, file, mode=mode, pdf_password=pdf_password,
        incognito=incognito, source=source, idempotency_key=idempotency_key,
    )
    return await _respond(request, scan, caller.user_id, wait)


@router.post("/scans/json", status_code=202, summary="Scan a bank statement PDF (URL or base64)")
@m.limiter.limit(_RATE_LIMIT_API_SCAN, key_func=_rate_key)
async def create_scan_json(
    request: Request,
    body: ScanFromJsonRequest,
    wait: int = Query(0, ge=0, le=MAX_WAIT_SECONDS),
    idempotency_key: Optional[str] = Header(None, max_length=200),
    caller: Caller = Depends(get_api_or_session_user),
):
    """Same as `POST /v1/scans`, for agents that have a link or base64 instead of a file."""
    if _idem_get(caller.user_id, idempotency_key) is None:
        if body.url:
            content, filename = await fetch_remote_pdf(body.url, caller.user_id)
        else:
            content, filename = decode_base64_pdf(body.file_base64), "statement.pdf"
    else:
        content, filename = b"", "statement.pdf"  # retry: start_scan returns the first scan
    scan = await start_scan(
        request, caller.user_id, _upload(content, body.filename or filename),
        mode=body.mode, pdf_password=body.pdf_password, incognito=body.incognito,
        source="api" if caller.via_api_key else "web", idempotency_key=idempotency_key,
    )
    return await _respond(request, scan, caller.user_id, wait)


@router.get("/scans/{scan_id}", summary="Get a scan's status and result")
@m.limiter.limit(_RATE_LIMIT_API_READ, key_func=_rate_key)
async def get_scan_v1(
    request: Request,
    scan_id: str,
    wait: int = Query(0, ge=0, le=MAX_WAIT_SECONDS),
    caller: Caller = Depends(get_api_or_session_user),
):
    """`status` is running, done or error. When done, `result` holds `transactions`
    (date, description, amount, type credit/debit, category, balance), `summary_by_category`,
    `reconciliation` (opening/closing balance check) and `currency`."""
    if wait > 0:
        return JSONResponse(jsonable_encoder(await wait_for_scan(scan_id, caller.user_id, wait)))
    return JSONResponse(jsonable_encoder(scan_view(scan_id, caller.user_id)))


@router.get("/scans/{scan_id}/export", summary="Download a finished scan as CSV, Excel, QuickBooks or Xero")
@m.limiter.limit(_RATE_LIMIT_API_READ, key_func=_rate_key)
def export_scan_v1(
    request: Request,
    scan_id: str,
    format: ExportFormatV1 = Query("csv"),
    include_categories: bool = Query(True),
    caller: Caller = Depends(get_api_or_session_user),
):
    content, filename, media_type = export_scan(scan_id, caller.user_id, format, include_categories)
    return Response(content=content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/usage", summary="Pages left on this account")
@m.limiter.limit(_RATE_LIMIT_API_READ, key_func=_rate_key)
def usage_v1(request: Request, caller: Caller = Depends(get_api_or_session_user)):
    return usage(caller.user_id)


def openapi_schema() -> dict:
    schema = get_openapi(
        title="Bank Statement Scanner API",
        version="1.0.0",
        description=(
            "Convert bank statement PDFs into structured transactions. "
            "Authenticate with `Authorization: Bearer <API key>` (create one in Account settings). "
            "Scans spend pages from your account: 1 page per PDF page, 2 in accurate mode."
        ),
        routes=router.routes,
        servers=[{"url": os.environ.get("PUBLIC_API_URL", "https://pdf-reading-agent.onrender.com")}],
    )
    schema.setdefault("components", {})["securitySchemes"] = {"apiKey": {"type": "http", "scheme": "bearer"}}
    schema["security"] = [{"apiKey": []}]
    return schema


@router.get("/openapi.json", include_in_schema=False)
def openapi_v1():
    return openapi_schema()
