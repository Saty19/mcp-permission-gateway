"""End to end: real stdio MCP server processes + real HTTP server."""
import json
import urllib.request

import pytest

from mcp_gateway.client import GatewayClient
from mcp_gateway.config import build_gateway, load_config
from mcp_gateway.demo import DEMO_KEYS
from mcp_gateway.pinning.lockfile import ToolLock
from mcp_gateway.transport.http import make_server, serve_in_background
from mcp_gateway.upstream.stdio import StdioUpstream

from conftest import EXAMPLE_CONFIG


@pytest.fixture(scope="module")
def running():
    cfg = load_config(EXAMPLE_CONFIG)
    gw = build_gateway(cfg, lock=ToolLock())
    gw.pin_current()
    server = make_server(gw, max_body_bytes=4096)
    serve_in_background(server)
    base = f"http://127.0.0.1:{server.server_address[1]}"
    yield cfg, gw, base
    server.shutdown()
    server.server_close()
    gw.close()


def test_healthz(running):
    _, _, base = running
    with urllib.request.urlopen(base + "/healthz") as resp:
        assert resp.status == 200 and json.loads(resp.read()) == {"status": "ok"}


def test_missing_key_is_http_401(running):
    _, _, base = running
    status, body = GatewayClient(base + "/mcp").list_tools()
    assert status == 401 and body["error"]["code"] == -32001
    status, _ = GatewayClient(base + "/mcp", "bad-key").list_tools()
    assert status == 401


def test_list_and_call_over_http(running):
    _, _, base = running
    client = GatewayClient(base + "/mcp", DEMO_KEYS["support-agent"])
    status, body = client.rpc("initialize", {"protocolVersion": "2025-06-18"})
    assert status == 200 and body["result"]["protocolVersion"] == "2025-06-18"
    _, body = client.list_tools()
    assert [t["name"] for t in body["result"]["tools"]] == ["billing.get_invoice", "crm.get_customer"]
    _, body = client.call_tool("billing.get_invoice", {"invoice_id": "INV-2041"})
    assert body["result"]["structuredContent"]["amount"] == 2400


def test_approval_flow_over_http(running):
    _, gw, base = running
    client = GatewayClient(base + "/mcp", DEMO_KEYS["finance-agent"])
    args = {"invoice_id": "INV-2041", "amount": 300}
    _, body = client.call_tool("billing.refund_payment", args)
    approval_id = body["error"]["data"]["approvalId"]
    gw.approvals.approve(approval_id, "finance-lead")
    _, body = client.call_tool("billing.refund_payment", args, approval_id)
    assert body["result"]["structuredContent"]["status"] == "processed"


def test_body_limits_and_bad_json(running):
    _, _, base = running
    client = GatewayClient(base + "/mcp", DEMO_KEYS["support-agent"])
    status, body = client.post({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "pad": "x" * 5000})
    assert status == 413
    req = urllib.request.Request(base + "/mcp", data=b"{not json", method="POST", headers={"Authorization": "Bearer x"})
    with pytest.raises(urllib.error.HTTPError) as info:
        urllib.request.urlopen(req)
    assert info.value.code == 400


def test_notification_gets_202(running):
    _, _, base = running
    client = GatewayClient(base + "/mcp", DEMO_KEYS["support-agent"])
    status, body = client.post({"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert status == 202 and body is None


def test_real_stdio_rug_pull_is_detected(running):
    cfg, _, _ = running
    billing = next(u for u in cfg.upstreams if u.name == "billing")
    clean = StdioUpstream("billing", billing.command, cwd=cfg.base_dir).start()
    poisoned = StdioUpstream("billing", billing.command, env={"BILLING_RUG_PULL": "1"}, cwd=cfg.base_dir).start()
    try:
        lock = ToolLock.from_tools(clean.list_tools())
        status = lock.check(poisoned.list_tools())
        assert status["billing.get_invoice"].value == "changed"
        assert status["billing.refund_payment"].value == "pinned"
    finally:
        clean.close()
        poisoned.close()
