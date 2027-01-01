import sys

import pytest

from mcp_gateway.config import ConfigError, load_config

from conftest import EXAMPLE_CONFIG


def test_example_config_loads():
    cfg = load_config(EXAMPLE_CONFIG)
    assert [u.name for u in cfg.upstreams] == ["crm", "billing"]
    assert cfg.upstreams[0].command[0] == sys.executable
    assert cfg.lockfile.name == "tools.lock.json"
    assert all(i["key_hash"].startswith("sha256:") for i in cfg.identities)


def test_unknown_role_is_rejected(tmp_path):
    path = tmp_path / "g.yaml"
    path.write_text("identities:\n  - {agent_id: a, key_hash: 'sha256:" + "0" * 64 + "', roles: [admin]}\npolicy: {roles: {}}\n")
    with pytest.raises(ConfigError, match="unknown role"):
        load_config(path)


def test_bad_upstream_name_is_rejected(tmp_path):
    path = tmp_path / "g.yaml"
    path.write_text("upstreams:\n  - {name: 'a.b', command: [x]}\n")
    with pytest.raises(ConfigError):
        load_config(path)


def test_plaintext_key_is_rejected(tmp_path):
    path = tmp_path / "g.yaml"
    path.write_text("identities:\n  - {agent_id: a, key_hash: hunter2, roles: []}\n")
    with pytest.raises(ConfigError):
        load_config(path)
