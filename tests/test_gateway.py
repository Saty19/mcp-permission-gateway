import json

import pytest

from mcp_gateway.gateway.core import Unauthorized
from mcp_gateway.gateway.jsonrpc import APPROVAL_REQUIRED, FORBIDDEN, INVALID_REQUEST, METHOD_NOT_FOUND, RATE_LIMITED, UPSTREAM_ERROR
from mcp_gateway.upstream.inprocess import InProcessUpstream

from conftest import KEYS, call, make_upstreams

SUPPORT, FINANCE, OPS = KEYS["support"], KEYS["finance"], KEYS["ops"]
REFUND = {"invoice_id": "INV-2041", "amount": 1200}


def err(resp):
    return resp["error"]["code"], resp["error"].get("data", {}).get("check")


def test_unauthenticated_requests_are_rejected_and_audited(gateway):
    with pytest.raises(Unauthorized):
        gateway.handle("wrong", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    with pytest.raises(Unauthorized):
        gateway.handle(None, "not even json-rpc")
    assert [r["check"] for r in gateway.audit.records] == ["auth", "auth"]


def test_initialize_and_ping(gateway):
    resp = gateway.handle(SUPPORT, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert resp["result"]["serverInfo"]["name"] == "mcp-permission-gateway"
    assert gateway.handle(SUPPORT, {"jsonrpc": "2.0", "id": 2, "method": "ping"})["result"] == {}


def test_tools_list_is_filtered_per_agent(gateway):
    names = lambda key: [t["name"] for t in gateway.handle(key, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]]
    assert names(SUPPORT) == ["billing.get_invoice", "crm.get_customer"]
    assert names(FINANCE) == ["billing.get_invoice", "billing.refund_payment", "crm.get_customer"]


def test_allowed_call_reaches_upstream(gateway):
    resp = call(gateway, SUPPORT, "crm.get_customer", {"customer_id": "C-1001"})
    assert resp["result"]["structuredContent"]["name"] == "Asha Rao"
    assert gateway.upstreams["crm"].calls == [("get_customer", {"customer_id": "C-1001"})]


def test_out_of_scope_call_never_reaches_upstream(gateway):
    assert err(call(gateway, SUPPORT, "billing.refund_payment", REFUND)) == (FORBIDDEN, "scope")
    assert err(call(gateway, FINANCE, "crm.delete_customer", {"customer_id": "C-1001"})) == (FORBIDDEN, "scope")
    assert err(call(gateway, SUPPORT, "crm.no_such_tool", {})) == (FORBIDDEN, "scope")
    assert gateway.upstreams["billing"].calls == [] and gateway.upstreams["crm"].calls == []


def test_schema_violations_are_blocked(gateway):
    assert err(call(gateway, SUPPORT, "crm.get_customer", {"customer_id": "C-1001", "debug": "x"})) == (FORBIDDEN, "schema")
    assert err(call(gateway, SUPPORT, "crm.get_customer", {"customer_id": "1; DROP TABLE"})) == (FORBIDDEN, "schema")
    assert err(call(gateway, SUPPORT, "crm.get_customer", {})) == (FORBIDDEN, "schema")
    assert gateway.upstreams["crm"].calls == []


def test_destructive_call_needs_single_use_approval(gateway):
    held = call(gateway, FINANCE, "billing.refund_payment", REFUND)
    assert err(held) == (APPROVAL_REQUIRED, "approval")
    approval_id = held["error"]["data"]["approvalId"]
    assert gateway.upstreams["billing"].calls == []
    gateway.approvals.approve(approval_id, "finance-lead")
    ok = call(gateway, FINANCE, "billing.refund_payment", REFUND, approval_id)
    assert ok["result"]["structuredContent"]["status"] == "processed"
    again = call(gateway, FINANCE, "billing.refund_payment", REFUND, approval_id)
    assert err(again) == (APPROVAL_REQUIRED, "approval")
    assert again["error"]["data"]["approvalId"] != approval_id
    assert len(gateway.upstreams["billing"].calls) == 1


def test_approval_cannot_be_reused_for_other_arguments(gateway):
    approval_id = call(gateway, FINANCE, "billing.refund_payment", REFUND)["error"]["data"]["approvalId"]
    gateway.approvals.approve(approval_id, "finance-lead")
    swapped = call(gateway, FINANCE, "billing.refund_payment", {**REFUND, "amount": 4999}, approval_id)
    assert err(swapped) == (APPROVAL_REQUIRED, "approval")
    assert gateway.upstreams["billing"].calls == []


def test_argument_rules_block_before_approval(gateway):
    assert err(call(gateway, FINANCE, "billing.refund_payment", {**REFUND, "amount": 75000})) == (FORBIDDEN, "arguments")
    assert gateway.approvals.pending() == []


def test_rate_limit_per_agent(gateway, clock):
    results = [call(gateway, OPS, "crm.get_customer", {"customer_id": "C-1002"}) for _ in range(4)]
    assert ["result" in r for r in results] == [True, True, True, False]
    assert err(results[-1]) == (RATE_LIMITED, "rate-limit")
    clock.now += 20  # 3/min -> one token every 20 s
    assert "result" in call(gateway, OPS, "crm.get_customer", {"customer_id": "C-1002"})


def test_rug_pull_quarantines_tool(gateway):
    _, poisoned = make_upstreams(rug_pull=True)
    drift = gateway.replace_upstream(poisoned)
    assert drift["billing.get_invoice"].value == "changed"
    assert drift["billing.refund_payment"].value == "pinned"
    assert set(gateway.findings) == {"billing.get_invoice"}
    listed = gateway.handle(SUPPORT, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]
    assert [t["name"] for t in listed] == ["crm.get_customer"]
    assert err(call(gateway, SUPPORT, "billing.get_invoice", {"invoice_id": "INV-2041"})) == (FORBIDDEN, "pinning")
    assert poisoned.calls == []


def test_repinning_a_poisoned_tool_still_blocks_on_scan(gateway):
    _, poisoned = make_upstreams(rug_pull=True)
    gateway.replace_upstream(poisoned)
    gateway.pin_current()
    assert err(call(gateway, SUPPORT, "billing.get_invoice", {"invoice_id": "INV-2041"})) == (FORBIDDEN, "tool-scan")


def test_unpinned_new_tools_are_blocked(keystore):
    from mcp_gateway.gateway.core import Gateway
    from mcp_gateway.policy.engine import PolicyEngine
    from conftest import POLICY

    gw = Gateway(make_upstreams(), PolicyEngine.from_dict(POLICY), keystore)
    gw.refresh()  # nothing pinned yet
    assert err(call(gw, SUPPORT, "crm.get_customer", {"customer_id": "C-1001"})) == (FORBIDDEN, "pinning")


def test_protocol_edges(gateway):
    assert gateway.handle(SUPPORT, {"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert gateway.handle(SUPPORT, {"jsonrpc": "2.0", "id": 1, "method": "resources/list"})["error"]["code"] == METHOD_NOT_FOUND
    assert gateway.handle(SUPPORT, {"id": 1, "method": "tools/list"})["error"]["code"] == INVALID_REQUEST
    assert gateway.handle(SUPPORT, [1, 2])["error"]["code"] == INVALID_REQUEST
    bad = gateway.handle(SUPPORT, {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": 5}})
    assert bad["error"]["code"] == -32602


def test_upstream_errors_are_generic_to_the_agent(gateway):
    resp = call(gateway, SUPPORT, "crm.get_customer", {"customer_id": "C-9999"})
    assert resp["error"] == {"code": UPSTREAM_ERROR, "message": "Upstream tool failed"}
    assert gateway.audit.records[-1]["check"] == "upstream"


def test_audit_keeps_argument_names_not_values(gateway):
    call(gateway, SUPPORT, "crm.get_customer", {"customer_id": "C-1001"})
    call(gateway, FINANCE, "billing.refund_payment", REFUND)
    dumped = json.dumps(gateway.audit.records)
    assert "C-1001" not in dumped and "1200" not in dumped
    assert gateway.audit.records[-1]["arg_keys"] == ["amount", "invoice_id"]
    assert gateway.audit.counts() == {"allow": 1, "hold": 1}
