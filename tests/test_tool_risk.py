from mcp_gateway.domain.models import Risk, ToolDescriptor
from mcp_gateway.policy.engine import PolicyEngine


def test_read_only_hint_classifies_as_read_without_approval():
    engine = PolicyEngine.from_dict({"roles": {}})
    tool = ToolDescriptor("crm", "list_customers", annotations={"readOnlyHint": True})
    assert tool.declared_risk is Risk.READ
    assert engine.risk_of(tool) is Risk.READ
    assert not engine.requires_approval(tool)


def test_read_only_hint_takes_precedence_over_destructive_hint():
    engine = PolicyEngine.from_dict({"roles": {}})
    tool = ToolDescriptor(
        "crm",
        "search_customers",
        annotations={"readOnlyHint": True, "destructiveHint": True},
    )
    assert tool.declared_risk is Risk.READ
    assert not engine.requires_approval(tool)


def test_destructive_hint_true_requires_approval():
    engine = PolicyEngine.from_dict({"roles": {}})
    tool = ToolDescriptor("crm", "delete_customer", annotations={"destructiveHint": True})
    assert tool.declared_risk is Risk.DESTRUCTIVE
    assert engine.risk_of(tool) is Risk.DESTRUCTIVE
    assert engine.requires_approval(tool)


def test_destructive_hint_false_classifies_as_write():
    engine = PolicyEngine.from_dict({"roles": {}})
    tool = ToolDescriptor("crm", "update_note", annotations={"destructiveHint": False})
    assert tool.declared_risk is Risk.WRITE
    assert engine.risk_of(tool) is Risk.WRITE
    assert not engine.requires_approval(tool)


def test_missing_annotations_defaults_to_destructive_and_requires_approval():
    engine = PolicyEngine.from_dict({"roles": {}})
    tool = ToolDescriptor("crm", "mystery_tool")
    assert tool.declared_risk is Risk.DESTRUCTIVE
    assert engine.risk_of(tool) is Risk.DESTRUCTIVE
    assert engine.requires_approval(tool)


def test_risk_overrides_can_escalate_read_only_tool_to_destructive():
    engine = PolicyEngine.from_dict(
        {"roles": {}, "risk_overrides": {"crm.export_*": "destructive"}}
    )
    tool = ToolDescriptor("crm", "export_all", annotations={"readOnlyHint": True})
    assert tool.declared_risk is Risk.READ
    assert engine.risk_of(tool) is Risk.DESTRUCTIVE
    assert engine.requires_approval(tool)
