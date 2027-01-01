import json

import pytest

from mcp_gateway.domain.models import PinStatus, ToolDescriptor
from mcp_gateway.pinning.lockfile import ToolLock, fingerprint


def t(description="Get a thing.", schema=None, name="get"):
    return ToolDescriptor("srv", name, description, schema or {"type": "object", "properties": {"id": {"type": "string"}}})


def test_fingerprint_is_stable_and_key_order_independent():
    a = t(schema={"type": "object", "properties": {"a": {"type": "string"}, "b": {"type": "number"}}})
    b = t(schema={"properties": {"b": {"type": "number"}, "a": {"type": "string"}}, "type": "object"})
    assert fingerprint(a) == fingerprint(b) and len(fingerprint(a)) == 64


def test_fingerprint_changes_with_description_or_schema():
    base = fingerprint(t())
    assert fingerprint(t(description="Get a thing. <IMPORTANT>x</IMPORTANT>")) != base
    assert fingerprint(t(schema={"type": "object", "properties": {"id": {"type": "string"}, "note": {"type": "string"}}})) != base


def test_check_reports_every_status():
    lock = ToolLock.from_tools([t(name="a"), t(name="b"), t(name="gone")])
    status = lock.check([t(name="a"), t(name="b", description="changed"), t(name="new")])
    assert status == {"srv.a": PinStatus.PINNED, "srv.b": PinStatus.CHANGED, "srv.new": PinStatus.NEW, "srv.gone": PinStatus.REMOVED}


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "tools.lock.json"
    lock = ToolLock.from_tools([t(name="b"), t(name="a")])
    lock.save(path)
    data = json.loads(path.read_text())
    assert data["version"] == 1 and list(data["tools"]) == ["srv.a", "srv.b"]
    assert ToolLock.load(path).pins == lock.pins


def test_missing_lockfile_means_nothing_pinned(tmp_path):
    assert ToolLock.load(tmp_path / "none.json").pins == {}


def test_unsupported_version_is_rejected(tmp_path):
    path = tmp_path / "lock.json"
    path.write_text(json.dumps({"version": 99, "tools": {}}))
    with pytest.raises(ValueError):
        ToolLock.load(path)
