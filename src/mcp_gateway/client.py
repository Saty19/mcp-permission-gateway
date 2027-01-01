"""Tiny HTTP client for the gateway (used by the demo and tests)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


class GatewayClient:
    def __init__(self, url: str, api_key: str | None = None, timeout: float = 10.0):
        self.url = url
        self.api_key = api_key
        self.timeout = timeout
        self._id = 0

    def post(self, payload: Any) -> tuple[int, Any]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(self.url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read()
                return resp.status, json.loads(body) if body else None
        except urllib.error.HTTPError as err:
            body = err.read()
            return err.code, json.loads(body) if body else None

    def rpc(self, method: str, params: dict[str, Any] | None = None) -> tuple[int, Any]:
        self._id += 1
        return self.post({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}})

    def list_tools(self) -> tuple[int, Any]:
        return self.rpc("tools/list")

    def call_tool(self, name: str, arguments: dict[str, Any], approval_id: str | None = None) -> tuple[int, Any]:
        params: dict[str, Any] = {"name": name, "arguments": arguments}
        if approval_id:
            params["_meta"] = {"approvalId": approval_id}
        return self.rpc("tools/call", params)
