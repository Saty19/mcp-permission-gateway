from __future__ import annotations

from typing import Any, Protocol

from ..domain.models import ToolDescriptor


class UpstreamError(RuntimeError):
    """An upstream MCP server failed, timed out or returned a JSON-RPC error."""


class Upstream(Protocol):
    name: str

    def list_tools(self) -> list[ToolDescriptor]: ...

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]: ...

    def close(self) -> None: ...
