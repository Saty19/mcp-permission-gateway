import pytest

from mcp_gateway.domain.models import Identity, Risk, ToolDescriptor
from mcp_gateway.policy.engine import PolicyEngine

from conftest import POLICY

ENGINE = PolicyEngine.from_dict(POLICY)


def tool(name, annotations=None):
    server, _, tname = name.partition(".")
    return ToolDescriptor(server, tname, annotations=annotations or {})


def ident(*roles):
    return Identity("a", tuple(roles))


def test_default_deny_without_roles():
    assert not ENGINE.in_scope(ident(), tool("crm.get_customer"))


def test_glob_allow():
    assert ENGINE.in_scope(ident("support"), tool("crm.get_customer"))
    assert not ENGINE.in_scope(ident("support"), tool("crm.update_customer_email"))


def test_deny_in_any_role_wins():
    engine = PolicyEngine.from_dict({"roles": {"a": {"allow": ["crm.*"]}, "b": {"deny": ["crm.delete_*"]}}})
    assert engine.in_scope(ident("a"), tool("crm.delete_customer"))
    assert not engine.in_scope(ident("a", "b"), tool("crm.delete_customer"))


def test_unknown_role_grants_nothing():
    assert not ENGINE.in_scope(ident("admin"), tool("crm.get_customer"))


def test_declared_risk_uses_cautious_mcp_defaults():
    assert tool("x.a", {"readOnlyHint": True}).declared_risk is Risk.READ
    assert tool("x.b", {"readOnlyHint": False, "destructiveHint": False}).declared_risk is Risk.WRITE
    assert tool("x.c").declared_risk is Risk.DESTRUCTIVE


def test_risk_override_beats_annotations():
    engine = PolicyEngine.from_dict({"roles": {}, "risk_overrides": {"crm.update_*": "destructive"}})
    t = tool("crm.update_customer_email", {"readOnlyHint": False, "destructiveHint": False})
    assert engine.risk_of(t) is Risk.DESTRUCTIVE and engine.requires_approval(t)


def test_only_destructive_needs_approval_by_default():
    assert not ENGINE.requires_approval(tool("crm.get_customer", {"readOnlyHint": True}))
    assert ENGINE.requires_approval(tool("billing.refund_payment", {"destructiveHint": True}))


def test_argument_rules():
    engine = PolicyEngine.from_dict({"roles": {}, "argument_rules": {"x.*": {
        "amount": {"max": 10, "min": 1}, "mode": {"enum": ["a"]}, "note": {"max_length": 3}, "code": {"pattern": "[A-Z]+"}}}})
    t = tool("x.y")
    assert engine.check_arguments(t, {"amount": 5, "mode": "a", "note": "ok", "code": "AB"}) == []
    errors = engine.check_arguments(t, {"amount": 11, "mode": "b", "note": "long", "code": "ab"})
    assert len(errors) == 4
    assert engine.check_arguments(tool("other.y"), {"amount": 99}) == []


def test_from_dict_rejects_bad_config():
    with pytest.raises(ValueError):
        PolicyEngine.from_dict({"approval_required_for": ["scary"]})
    with pytest.raises(ValueError):
        PolicyEngine.from_dict({"argument_rules": {"x.y": {"a": {"maximum": 3}}}})
