import pytest

from mcp_gateway.approvals.store import ApprovalStore

ARGS = {"invoice_id": "INV-2041", "amount": 1200}


def test_request_is_pending_and_deduplicated():
    store = ApprovalStore()
    a = store.request("fin", "billing.refund_payment", ARGS)
    b = store.request("fin", "billing.refund_payment", dict(reversed(list(ARGS.items()))))
    assert a.id == b.id == "apr-0001" and a.status == "pending"
    assert store.pending() == [a]


def test_approval_is_single_use():
    store = ApprovalStore()
    req = store.request("fin", "t", ARGS)
    store.approve(req.id, "lead")
    assert store.consume(req.id, "fin", "t", ARGS)
    assert not store.consume(req.id, "fin", "t", ARGS)
    assert store.get(req.id).status == "used"


def test_approval_is_bound_to_arguments_agent_and_tool():
    store = ApprovalStore()
    req = store.request("fin", "t", ARGS)
    store.approve(req.id, "lead")
    assert not store.consume(req.id, "fin", "t", {**ARGS, "amount": 1300})
    assert not store.consume(req.id, "other", "t", ARGS)
    assert not store.consume(req.id, "fin", "t2", ARGS)
    assert store.consume(req.id, "fin", "t", ARGS)


def test_rejected_or_pending_cannot_be_consumed():
    store = ApprovalStore()
    pending = store.request("fin", "t", ARGS)
    assert not store.consume(pending.id, "fin", "t", ARGS)
    store.reject(pending.id, "lead")
    assert not store.consume(pending.id, "fin", "t", ARGS)


def test_decisions_are_final_and_need_an_approver():
    store = ApprovalStore()
    req = store.request("fin", "t", ARGS)
    with pytest.raises(ValueError):
        store.approve(req.id, "")
    store.approve(req.id, "lead")
    with pytest.raises(ValueError):
        store.reject(req.id, "lead")
    with pytest.raises(KeyError):
        store.approve("apr-9999", "lead")
