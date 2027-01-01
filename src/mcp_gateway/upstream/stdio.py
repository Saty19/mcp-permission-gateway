"""Connects to a real MCP server over stdio (newline-delimited JSON-RPC 2.0)."""
from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
from typing import Any

from .. import __version__
from ..domain.models import ToolDescriptor
from .base import UpstreamError

PROTOCOL_VERSION = "2025-06-18"


class StdioUpstream:
    def __init__(self, name: str, command: list[str], env: dict[str, str] | None = None, cwd: str | os.PathLike | None = None, timeout: float = 10.0):
        self.name = name
        self._command = command
        self._env = env or {}
        self._cwd = cwd
        self._timeout = timeout
        self._proc: subprocess.Popen[str] | None = None
        self._lines: "queue.Queue[str | None]" = queue.Queue()
        self._next_id = 0
        self.server_info: dict[str, Any] = {}

    def start(self) -> "StdioUpstream":
        self._proc = subprocess.Popen(
            self._command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            cwd=self._cwd,
            env={**os.environ, **self._env},
        )
        threading.Thread(target=self._pump, daemon=True).start()
        result = self._request(
            "initialize",
            {"protocolVersion": PROTOCOL_VERSION, "capabilities": {}, "clientInfo": {"name": "mcp-permission-gateway", "version": __version__}},
        )
        self.server_info = result.get("serverInfo", {})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return self

    def _pump(self) -> None:
        assert self._proc and self._proc.stdout
        for line in self._proc.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def _send(self, message: dict[str, Any]) -> None:
        if not self._proc or not self._proc.stdin or self._proc.poll() is not None:
            raise UpstreamError(f"{self.name}: upstream is not running")
        try:
            self._proc.stdin.write(json.dumps(message) + "\n")
            self._proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise UpstreamError(f"{self.name}: write failed") from exc

    def _request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._next_id += 1
        rid = self._next_id
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        deadline = time.monotonic() + self._timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise UpstreamError(f"{self.name}: timeout waiting for {method}")
            try:
                line = self._lines.get(timeout=remaining)
            except queue.Empty as exc:
                raise UpstreamError(f"{self.name}: timeout waiting for {method}") from exc
            if line is None:
                raise UpstreamError(f"{self.name}: upstream exited")
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("id") != rid:
                continue  # notifications or stale replies
            if "error" in msg:
                raise UpstreamError(f"{self.name}: {msg['error'].get('message', 'error')}")
            return msg.get("result") or {}

    def list_tools(self) -> list[ToolDescriptor]:
        tools: list[ToolDescriptor] = []
        cursor = None
        while True:
            result = self._request("tools/list", {"cursor": cursor} if cursor else {})
            tools.extend(ToolDescriptor.from_mcp(self.name, t) for t in result.get("tools", []))
            cursor = result.get("nextCursor")
            if not cursor:
                return tools

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return self._request("tools/call", {"name": name, "arguments": arguments})

    def close(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        if self._proc:
            for stream in (self._proc.stdin, self._proc.stdout):
                try:
                    if stream:
                        stream.close()
                except OSError:
                    pass
