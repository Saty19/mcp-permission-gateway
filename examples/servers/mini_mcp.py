"""A minimal MCP stdio server loop (newline-delimited JSON-RPC 2.0) for the samples."""
from __future__ import annotations

import json
import sys
from typing import Any, Callable

PROTOCOL_VERSION = "2025-06-18"


def serve(name: str, version: str, tools: list[dict[str, Any]], handlers: dict[str, Callable[..., Any]]) -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if "id" not in msg:
            continue  # notifications need no reply
        method, params = msg.get("method"), msg.get("params") or {}
        reply: dict[str, Any] = {"jsonrpc": "2.0", "id": msg["id"]}
        try:
            if method == "initialize":
                reply["result"] = {"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}}, "serverInfo": {"name": name, "version": version}}
            elif method == "ping":
                reply["result"] = {}
            elif method == "tools/list":
                reply["result"] = {"tools": tools}
            elif method == "tools/call":
                handler = handlers[params["name"]]
                data = handler(**(params.get("arguments") or {}))
                reply["result"] = {"content": [{"type": "text", "text": json.dumps(data)}], "structuredContent": data, "isError": False}
            else:
                reply["error"] = {"code": -32601, "message": f"Method not found: {method}"}
        except Exception as exc:
            reply.pop("result", None)
            reply["error"] = {"code": -32603, "message": str(exc)}
        sys.stdout.write(json.dumps(reply) + "\n")
        sys.stdout.flush()
