"""Remote MCP server (Streamable HTTP) at /mcp, so AI agents can scan bank statements.

Connect with:  claude mcp add --transport http bank-statement-scanner \
                 https://pdf-reading-agent.onrender.com/mcp --header "Authorization: Bearer bsk_live_..."

Auth: the same API keys as the REST API. Every request needs `Authorization: Bearer <key>`
(rejected with 401 before it reaches MCP), and each tool resolves the key to its account.
Tools are thin wrappers over api_v1's service functions, so pages, limits and errors
match the REST API exactly.
"""
from __future__ import annotations

import base64
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse

import api_v1
from auth import _user_id_for_api_key
from services.api_keys import is_api_key
from services.billing import _FRONTEND_URL

SCAN_WAIT_SECONDS = 75  # then hand back scan_id; the agent polls get_scan

mcp = MCPServer(
    name="bank-statement-scanner",
    title="Bank Statement Scanner",
    website_url="https://bankstatementscanner.com/mcp",
    instructions=(
        "Convert bank statement PDFs into structured transactions (date, description, amount, "
        "credit/debit, category, running balance) with an opening/closing balance check. "
        "Pass a public PDF link (direct, Google Drive or Dropbox) or the file as base64. "
        "Scans spend pages from the user's account: 1 page per PDF page (2 in accurate mode). "
        "Call get_balance first for large batches. If pages run out, give the user the top_up_url."
    ),
)


def _bearer(headers) -> str:
    auth = (headers or {}).get("authorization", "")
    scheme, _, token = auth.partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


async def _caller(ctx: Context) -> tuple[str, Request]:
    """(user_id, http request) for this tool call, from its API key."""
    request = getattr(ctx.request_context, "request", None)
    token = _bearer(getattr(request, "headers", None))
    if not is_api_key(token):
        raise ToolError(f"Missing API key. Create one at {_FRONTEND_URL}/settings#api-keys.")
    try:
        user_id = await run_in_threadpool(_user_id_for_api_key, token)
    except HTTPException as e:
        raise ToolError(str(e.detail))
    return user_id, request


def _tool_error(e: HTTPException) -> ToolError:
    d = e.detail
    if isinstance(d, dict):
        msg = str(d.get("detail") or d)
        if d.get("top_up_url"):
            msg += f" Top up: {d['top_up_url']}"
        return ToolError(msg)
    return ToolError(str(d))


def _scan_output(view: dict) -> dict[str, Any]:
    if view["status"] == "error":
        err = view.get("error") or {}
        raise _tool_error(HTTPException(err.get("status_code") or 422, err.get("detail") or "Scan failed"))
    if view["status"] == "running":
        return {
            "scan_id": view["scan_id"],
            "status": "running",
            "message": "Still scanning. Call get_scan with this scan_id in a few seconds.",
        }
    return {"scan_id": view["scan_id"], "status": "done", **(view.get("result") or {})}


@mcp.tool(title="Scan bank statement")
async def scan_bank_statement(
    ctx: Context,
    url: str | None = None,
    file_base64: str | None = None,
    filename: str | None = None,
    mode: Literal["fast", "balanced", "accurate"] = "fast",
    pdf_password: str | None = None,
) -> dict[str, Any]:
    """Extract every transaction from a bank statement PDF.

    Give exactly one of `url` (public PDF link: direct, Google Drive or Dropbox share link)
    or `file_base64` (the PDF bytes, base64). `mode`: fast (default), balanced, or accurate
    (best for poor scans, costs 2x). Costs 1 page of the user's balance per PDF page.
    Returns transactions, summary_by_category, reconciliation (opening/closing balance check)
    and currency. Long statements may return status "running": then call get_scan.
    """
    if bool(url) == bool(file_base64):
        raise ToolError("Give exactly one of url or file_base64.")
    user_id, request = await _caller(ctx)
    try:
        if url:
            content, name = await api_v1.fetch_remote_pdf(url, user_id)
        else:
            content, name = api_v1.decode_base64_pdf(file_base64), "statement.pdf"
        scan = await api_v1.start_scan(
            request, user_id, api_v1._upload(content, filename or name),
            mode=mode, pdf_password=pdf_password, source="mcp",
        )
        view = await api_v1.wait_for_scan(scan.id, user_id, SCAN_WAIT_SECONDS)
    except HTTPException as e:
        raise _tool_error(e)
    return _scan_output(view)


@mcp.tool(title="Get scan")
async def get_scan(ctx: Context, scan_id: str, wait_seconds: int = 30) -> dict[str, Any]:
    """Status and result of a scan started by scan_bank_statement. Waits up to `wait_seconds`
    (max 75) for a running scan to finish."""
    user_id, _ = await _caller(ctx)
    try:
        view = await api_v1.wait_for_scan(scan_id, user_id, min(max(wait_seconds, 0), SCAN_WAIT_SECONDS))
    except HTTPException as e:
        raise _tool_error(e)
    return _scan_output(view)


@mcp.tool(title="Export scan")
async def export_scan(
    ctx: Context,
    scan_id: str,
    format: Literal["csv", "quickbooks", "xero", "xlsx"] = "csv",
    include_categories: bool = True,
) -> dict[str, Any]:
    """A finished scan as a file. csv / quickbooks / xero come back as text (`content`) ready to
    save or import; xlsx comes back base64-encoded (`content_base64`)."""
    user_id, _ = await _caller(ctx)
    try:
        content, name, media_type = await run_in_threadpool(
            api_v1.export_scan, scan_id, user_id, format, include_categories
        )
    except HTTPException as e:
        raise _tool_error(e)
    if format == "xlsx":
        return {"filename": name, "media_type": media_type, "content_base64": base64.b64encode(content).decode()}
    return {"filename": name, "media_type": media_type, "content": content.decode("utf-8")}


@mcp.tool(title="Get page balance")
async def get_balance(ctx: Context) -> dict[str, Any]:
    """Pages left on the user's account, and where to buy more."""
    user_id, _ = await _caller(ctx)
    return await run_in_threadpool(api_v1.usage, user_id)


# --- ASGI wiring ---
# The session manager can run once per app, but the host app's lifespan can start
# more than once (tests open many TestClients). So each lifespan builds a fresh MCP
# app and `asgi_app` forwards to whichever one is current.

_current: dict[str, Any] = {"app": None}
_SECURITY = TransportSecuritySettings(enable_dns_rebinding_protection=False)  # behind auth + proxy


class _McpEndpoint:
    """ASGI endpoint for /mcp: checks the API key is present, then hands off to the live MCP app.

    A class instance (not a function) so Starlette's Route treats it as a raw ASGI app.
    """

    async def __call__(self, scope, receive, send):
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        if not is_api_key(_bearer(headers)):
            await JSONResponse(
                {"error": "Missing or invalid API key. Send Authorization: Bearer <your API key>."},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )(scope, receive, send)
            return
        inner = _current["app"]
        if inner is None:
            await JSONResponse({"error": "MCP server not started"}, status_code=503)(scope, receive, send)
            return
        await inner({**scope, "path": "/", "raw_path": b"/"}, receive, send)


endpoint = _McpEndpoint()


@asynccontextmanager
async def running():
    """Enter inside the host app's lifespan."""
    _current["app"] = mcp.streamable_http_app(
        streamable_http_path="/", stateless_http=True, json_response=True, transport_security=_SECURITY
    )
    try:
        async with mcp.session_manager.run():
            yield
    finally:
        _current["app"] = None
