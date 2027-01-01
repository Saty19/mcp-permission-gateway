import io
import json
import shutil

from mcp_gateway.cli import main

from conftest import EXAMPLE_CONFIG


def test_demo_runs_end_to_end(capsys, tmp_path):
    audit = tmp_path / "audit.jsonl"
    assert main(["demo", "--config", str(EXAMPLE_CONFIG), "--audit", str(audit)]) == 0
    out = capsys.readouterr().out
    for expected in [
        "5 tools pinned (billing: 2, crm: 3)",
        "401 Unauthorized",
        "sees 2 of 5 tools: billing.get_invoice, crm.get_customer",
        "DENY   [scope]",
        "DENY   [schema] arguments: unexpected property 'debug'",
        "HOLD   [approval] destructive tool needs human approval -> apr-0001",
        '"status": "processed"',
        "DENY   [arguments] amount=75000 exceeds max 5000",
        "3 ALLOW, 1 DENY   [rate-limit]",
        "billing.get_invoice CHANGED",
        "conceal-from-user, hidden-instruction-tag, sensitive-file",
        "DENY   [pinning]",
        "tool calls: 5 allowed, 5 denied, 2 held for approval",
    ]:
        assert expected in out, expected
    assert len(audit.read_text().splitlines()) == 15


def test_committed_lockfile_matches_sample_servers(capsys):
    assert main(["check", "--config", str(EXAMPLE_CONFIG)]) == 0
    assert "OK: all tools match the lockfile" in capsys.readouterr().out


def test_pin_then_check_detects_drift(tmp_path, capsys):
    work = tmp_path / "examples"
    shutil.copytree(EXAMPLE_CONFIG.parent, work, ignore=shutil.ignore_patterns("output", "__pycache__"))
    (work / "tools.lock.json").unlink()
    assert main(["pin", "--config", str(work / "gateway.yaml")]) == 0
    assert "5 tools written to tools.lock.json" in capsys.readouterr().out
    cfg = (work / "gateway.yaml").read_text().replace('"servers/billing_server.py"]', '"servers/billing_server.py"]\n    env: {BILLING_RUG_PULL: "1"}')
    (work / "gateway.yaml").write_text(cfg)
    assert main(["check", "--config", str(work / "gateway.yaml")]) == 1
    out = capsys.readouterr().out
    assert "changed  billing.get_invoice" in out and "FAIL: 1 tool(s) need review" in out


def test_key_commands(capsys, monkeypatch):
    assert main(["new-key"]) == 0
    assert "key_hash: sha256:" in capsys.readouterr().out
    monkeypatch.setattr("sys.stdin", io.StringIO("abc\n"))
    assert main(["hash-key"]) == 0
    assert capsys.readouterr().out.strip() == "sha256:ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_check_json_clean_lockfile(capsys):
    assert main(["check", "--json", "--config", str(EXAMPLE_CONFIG)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is True
    assert len(report["tools"]) == 5
    assert all(t["status"] == "pinned" and t["findings"] == [] for t in report["tools"])


def test_check_json_detects_drift(tmp_path, capsys):
    work = tmp_path / "examples"
    shutil.copytree(EXAMPLE_CONFIG.parent, work, ignore=shutil.ignore_patterns("output", "__pycache__"))
    (work / "tools.lock.json").unlink()
    assert main(["pin", "--config", str(work / "gateway.yaml")]) == 0
    capsys.readouterr()
    cfg = (work / "gateway.yaml").read_text().replace('"servers/billing_server.py"]', '"servers/billing_server.py"]\n    env: {BILLING_RUG_PULL: "1"}')
    (work / "gateway.yaml").write_text(cfg)
    assert main(["check", "--json", "--config", str(work / "gateway.yaml")]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is False
    changed = [t for t in report["tools"] if t["status"] != "pinned"]
    assert [t["name"] for t in changed] == ["billing.get_invoice"]
    assert changed[0]["status"] == "changed"
