from __future__ import annotations

from pathlib import Path

import pytest

import billing_server
import crm_server
from mcp_gateway.audit.log import AuditLog
from mcp_gateway.gateway.core import Gateway
from mcp_gateway.identity.keys import KeyStore, hash_key
from mcp_gateway.policy.engine import PolicyEngine
from mcp_gateway.ratelimit.bucket import RateLimiter
from mcp_gateway.upstream.inprocess import InProcessUpstream

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_CONFIG = ROOT / "examples" / "gateway.yaml"

KEYS = {"support": "test-support-key", "finance": "test-finance-key", "ops": "test-ops-key"}

POLICY = {
    "approval_required_for": ["destructive"],
    "roles": {
        "support": {"allow": ["crm.get_*", "billing.get_invoice"], "deny": ["*.delete_*"]},
        "finance": {"allow": ["billing.*", "crm.get_customer"], "deny": ["*.delete_*"]},
    },
    "argument_rules": {"billing.refund_payment": {"amount": {"max": 5000}}},
}


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def make_upstreams(rug_pull: bool = False):
    crm = InProcessUpstream("crm", crm_server.TOOLS, crm_server.HANDLERS)
    billing = InProcessUpstream("billing", billing_server.build_tools(rug_pull), billing_server.HANDLERS)
    return crm, billing


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def keystore():
    return KeyStore([
        {"agent_id": "support-agent", "key_hash": hash_key(KEYS["support"]), "roles": ["support"], "rate_per_minute": 30},
        {"agent_id": "finance-agent", "key_hash": hash_key(KEYS["finance"]), "roles": ["finance"], "rate_per_minute": 30},
        {"agent_id": "ops-agent", "key_hash": hash_key(KEYS["ops"]), "roles": ["support"], "rate_per_minute": 3},
    ])


@pytest.fixture
def gateway(keystore, clock):
    crm, billing = make_upstreams()
    gw = Gateway([crm, billing], PolicyEngine.from_dict(POLICY), keystore, audit=AuditLog(), limiter=RateLimiter(clock))
    gw.refresh()
    gw.pin_current()
    return gw


def call(gw, key, name, arguments, approval_id=None, rid=1):
    params = {"name": name, "arguments": arguments}
    if approval_id:
        params["_meta"] = {"approvalId": approval_id}
    return gw.handle(key, {"jsonrpc": "2.0", "id": rid, "method": "tools/call", "params": params})
