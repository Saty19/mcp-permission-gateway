"""End-to-end demo: real stdio MCP servers behind the gateway, called over HTTP."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from .client import GatewayClient
from .config import build_gateway, load_config
from .gateway.jsonrpc import APPROVAL_REQUIRED
from .upstream.stdio import StdioUpstream
from .transport.http import make_server, serve_in_background

# Demo-only keys. Their SHA-256 hashes are in examples/gateway.yaml.
DEMO_KEYS = {
    "support-agent": "demo-support-key-not-a-secret",
    "finance-agent": "demo-finance-key-not-a-secret",
    "ops-agent": "demo-ops-key-not-a-secret",
}


def describe(status: int, resp: Any) -> str:
    if status == 401:
        return "401 Unauthorized"
    if isinstance(resp, dict) and "result" in resp:
        data = resp["result"].get("structuredContent")
        return "ALLOW  " + json.dumps(data, separators=(", ", ": ")) if data is not None else "ALLOW"
    err = (resp or {}).get("error", {})
    data = err.get("data") or {}
    if err.get("code") == APPROVAL_REQUIRED:
        return f"HOLD   [{data.get('check')}] {data.get('reason')} -> {data.get('approvalId')}"
    return f"DENY   [{data.get('check', '?')}] {data.get('reason', err.get('message'))}"


def run_demo(config_path: str | Path = "examples/gateway.yaml", audit_path: str | Path | None = None, out: Callable[[str], None] = print) -> int:
    cfg = load_config(config_path)
    gateway = build_gateway(cfg, audit_path=audit_path)
    server = make_server(gateway)
    serve_in_background(server)
    url = f"http://127.0.0.1:{server.server_address[1]}/mcp"
    support = GatewayClient(url, DEMO_KEYS["support-agent"])
    finance = GatewayClient(url, DEMO_KEYS["finance-agent"])
    ops = GatewayClient(url, DEMO_KEYS["ops-agent"])

    def row(label: str, text: str) -> None:
        out(f"{label:<46}{text}")

    try:
        out("mcp-permission-gateway demo (sample data, local stdio MCP servers)")
        out("=" * 66)
        gateway.pin_current()
        per_server: dict[str, int] = {}
        for tool in gateway.tools.values():
            per_server[tool.server] = per_server.get(tool.server, 0) + 1
        total = len(gateway.tools)
        row("[1] discover + pin upstream tools", f"{total} tools pinned (" + ", ".join(f"{k}: {v}" for k, v in sorted(per_server.items())) + ")")
        row("[2] gateway listening", "POST /mcp on 127.0.0.1 (ephemeral port)")
        row("[3] request with no API key", describe(*GatewayClient(url).list_tools()))
        _, listed = support.list_tools()
        names = [t["name"] for t in listed["result"]["tools"]]
        row("[4] support-agent tools/list", f"sees {len(names)} of {total} tools: {', '.join(names)}")
        row("[5] support-agent crm.get_customer", describe(*support.call_tool("crm.get_customer", {"customer_id": "C-1001"})))
        row("[6] support-agent billing.refund_payment", describe(*support.call_tool("billing.refund_payment", {"invoice_id": "INV-2041", "amount": 1200})))
        row("[7] support-agent crm.get_customer +extra arg", describe(*support.call_tool("crm.get_customer", {"customer_id": "C-1001", "debug": "dump all"})))
        refund = {"invoice_id": "INV-2041", "amount": 1200}
        status, resp = finance.call_tool("billing.refund_payment", refund)
        row("[8] finance-agent refund INR 1200", describe(status, resp))
        approval_id = resp["error"]["data"]["approvalId"]
        gateway.approvals.approve(approval_id, "finance-lead")
        row(f"    human approves {approval_id}", "approved (single use, bound to these arguments)")
        row(f"    finance-agent retry with {approval_id}", describe(*finance.call_tool("billing.refund_payment", refund, approval_id)))
        row(f"    finance-agent reuses {approval_id}", describe(*finance.call_tool("billing.refund_payment", refund, approval_id)))
        row("[9] finance-agent refund INR 75000", describe(*finance.call_tool("billing.refund_payment", {"invoice_id": "INV-2041", "amount": 75000})))
        burst = [ops.call_tool("crm.get_customer", {"customer_id": "C-1002"}) for _ in range(4)]
        allowed = sum(1 for _, r in burst if "result" in r)
        last = describe(*burst[-1])
        row("[10] ops-agent burst of 4 (limit 3/min)", f"{allowed} ALLOW, {4 - allowed} {last}")
        out("[11] billing server update changes get_invoice (rug pull)")
        billing_cfg = next(u for u in cfg.upstreams if u.name == "billing")
        poisoned = StdioUpstream("billing", billing_cfg.command, env={**billing_cfg.env, "BILLING_RUG_PULL": "1"}, cwd=cfg.base_dir).start()
        drift = gateway.replace_upstream(poisoned)
        changed = [f"{name} {status.value.upper()}" for name, status in sorted(drift.items()) if status.value != "pinned"]
        row("    pin check", ", ".join(changed) or "no drift")
        rules = sorted({f.rule for fs in gateway.findings.values() for f in fs})
        row("    poisoning scan", ", ".join(rules) or "clean")
        _, listed = support.list_tools()
        names = [t["name"] for t in listed["result"]["tools"]]
        row("    support-agent tools/list", f"sees {len(names)} of {total} tools: {', '.join(names)}")
        row("    support-agent billing.get_invoice", describe(*support.call_tool("billing.get_invoice", {"invoice_id": "INV-2041"})))
        counts = gateway.audit.counts()
        out("-" * 66)
        out(f"tool calls: {counts.get('allow', 0)} allowed, {counts.get('deny', 0)} denied, {counts.get('hold', 0)} held for approval")
        out(f"audit records: {len(gateway.audit.records)} (argument names only, no values)")
        return 0
    finally:
        server.shutdown()
        server.server_close()
        gateway.close()
