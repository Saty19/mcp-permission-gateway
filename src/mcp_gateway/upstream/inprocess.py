"""In-process upstream for tests and embedding plain Python functions as tools."""
from __future__ import annotations

import json
from typing import Any, Callable

from ..domain.models import ToolDescriptor
from .base import UpstreamError


class InProcessUpstream:
    def __init__(self, name: str, tools: list[dict[str, Any]], handlers: dict[str, Callable[..., Any]]):
        self.name = name
        self._tools = tools
        self._handlers = handlers
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.closed = False

    def list_tools(self) -> list[ToolDescriptor]:
        return [ToolDescriptor.from_mcp(self.name, t) for t in self._tools]

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        handler = self._handlers.get(name)
        if handler is None:
            raise UpstreamError(f"{self.name}: unknown tool {name}")
        self.calls.append((name, dict(arguments)))
        try:
            data = handler(**arguments)
        except Exception as exc:  # surfaced as a generic upstream error
            raise UpstreamError(f"{self.name}.{name} failed: {exc}") from exc
        return {"content": [{"type": "text", "text": json.dumps(data, sort_keys=True)}], "structuredContent": data, "isError": False}

    def close(self) -> None:
        self.closed = True
