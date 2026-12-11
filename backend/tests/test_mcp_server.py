"""Remote MCP server at /mcp: auth gate, tool listing, scan via tool, errors as tool errors."""
import base64
import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from main import app
from services.api_keys import generate_key
from tests.test_api_v1 import _pdf, mocks  # noqa: F401  (fixture)

KEY = generate_key()
HEADERS = {
    "Authorization": f"Bearer {KEY}",
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
    "MCP-Protocol-Version": "2025-06-18",
}


def _rpc(c, method, params=None, headers=HEADERS):
    r = c.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})
    return r


def _call(c, name, args):
    r = _rpc(c, "tools/call", {"name": name, "arguments": args})
    assert r.status_code == 200, r.text
    return r.json()["result"]


@pytest.fixture
def mcp_client(mocks):  # noqa: F811
    with patch("store.get_user_id_by_api_key_hash", return_value="u-1"), patch("mcp_server.SCAN_WAIT_SECONDS", 10):
        with TestClient(app) as c:
            _rpc(c, "initialize", {
                "protocolVersion": "2025-06-18", "capabilities": {},
                "clientInfo": {"name": "test", "version": "0"},
            })
            yield c


def test_requires_api_key():
    with TestClient(app) as c:
        r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r.status_code == 401


def test_lists_tools(mcp_client):
    r = _rpc(mcp_client, "tools/list")
    names = {t["name"] for t in r.json()["result"]["tools"]}
    assert names == {"scan_bank_statement", "get_scan", "export_scan", "get_balance"}


def test_scan_and_export_via_tools(mcp_client, mocks):  # noqa: F811
    res = _call(mcp_client, "scan_bank_statement", {"file_base64": base64.b64encode(_pdf()).decode()})
    assert not res.get("isError"), res
    out = res.get("structuredContent") or json.loads(res["content"][0]["text"])
    assert out["status"] == "done" and out["transactions"][0]["description"] == "Coffee"
    assert mocks["usage_log"].call_args.kwargs["source"] == "mcp"
    mocks["recaptcha"].assert_not_called()

    exp = _call(mcp_client, "export_scan", {"scan_id": out["scan_id"], "format": "quickbooks"})
    exp_out = exp.get("structuredContent") or json.loads(exp["content"][0]["text"])
    assert "Coffee" in exp_out["content"]


def test_out_of_pages_is_tool_error_with_top_up(mcp_client):
    with patch("main.ensure_free_grant", return_value={"free_pages": 0}):
        res = _call(mcp_client, "scan_bank_statement", {"file_base64": base64.b64encode(_pdf()).decode()})
    assert res["isError"] is True
    assert "settings#billing" in res["content"][0]["text"]


def test_needs_exactly_one_source(mcp_client):
    res = _call(mcp_client, "scan_bank_statement", {})
    assert res["isError"] is True


def test_revoked_key_is_tool_error(mcp_client):
    with patch("store.get_user_id_by_api_key_hash", return_value=None):
        res = _call(mcp_client, "get_balance", {})
    assert res["isError"] is True and "revoked" in res["content"][0]["text"]
