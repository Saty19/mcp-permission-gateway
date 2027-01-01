"""Command line: demo | pin | check | serve | new-key | hash-key."""
from __future__ import annotations

import argparse
import json
import sys

from .config import build_gateway, load_config
from .demo import run_demo
from .identity.keys import generate_key, hash_key
from .pinning.lockfile import ToolLock
from .transport.http import make_server


def _cmd_pin(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    if cfg.lockfile is None:
        print("config has no lockfile path", file=sys.stderr)
        return 2
    gateway = build_gateway(cfg, lock=ToolLock())
    try:
        lock = gateway.pin_current()
        lock.save(cfg.lockfile)
        for name, digest in sorted(lock.pins.items()):
            print(f"pinned  {name:<28} sha256:{digest[:16]}...")
        for name, findings in sorted(gateway.findings.items()):
            print(f"WARNING {name}: poisoning scan found {', '.join(f.rule for f in findings)}")
        print(f"{len(lock.pins)} tools written to {cfg.lockfile.name}")
    finally:
        gateway.close()
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    gateway = build_gateway(cfg)
    try:
        problems = 0
        tools = []
        for name, status in sorted(gateway.refresh().items()):
            flag = gateway.findings.get(name)
            if status.value != "pinned" or flag:
                problems += 1
            tools.append({"name": name, "status": status.value, "findings": [f.rule for f in flag] if flag else []})
        if args.json:
            print(json.dumps({"ok": problems == 0, "tools": tools}, indent=2))
        else:
            for tool in tools:
                line = f"{tool['status']:<8} {tool['name']}"
                if tool["findings"]:
                    line += "  scan: " + ", ".join(tool["findings"])
                print(line)
            print("OK: all tools match the lockfile" if problems == 0 else f"FAIL: {problems} tool(s) need review")
        return 0 if problems == 0 else 1
    finally:
        gateway.close()


def _cmd_serve(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    gateway = build_gateway(cfg)
    server = make_server(gateway, args.host, args.port)
    print(f"mcp-permission-gateway on http://{args.host}:{server.server_address[1]}/mcp")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        gateway.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mcp-gateway", description="Zero-trust permission gateway for MCP tools.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="run the end-to-end demo")
    d.add_argument("--config", default="examples/gateway.yaml")
    d.add_argument("--audit", help="write the audit trail to this JSONL file")
    for name, help_text in (("pin", "pin current tool manifests to the lockfile"), ("check", "compare upstream tools with the lockfile")):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--config", default="examples/gateway.yaml")
        if name == "check":
            p.add_argument("--json", action="store_true", help="print machine-readable JSON instead of text")
    s = sub.add_parser("serve", help="serve the gateway over HTTP")
    s.add_argument("--config", default="examples/gateway.yaml")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    sub.add_parser("new-key", help="generate an API key and its hash")
    sub.add_parser("hash-key", help="hash an API key read from stdin")
    args = parser.parse_args(argv)

    if args.cmd == "demo":
        return run_demo(args.config, args.audit)
    if args.cmd == "pin":
        return _cmd_pin(args)
    if args.cmd == "check":
        return _cmd_check(args)
    if args.cmd == "serve":
        return _cmd_serve(args)
    if args.cmd == "new-key":
        key = generate_key()
        print(f"key:      {key}\nkey_hash: {hash_key(key)}")
        return 0
    if args.cmd == "hash-key":
        key = sys.stdin.readline().strip()
        if not key:
            print("no key on stdin", file=sys.stderr)
            return 2
        print(hash_key(key))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
