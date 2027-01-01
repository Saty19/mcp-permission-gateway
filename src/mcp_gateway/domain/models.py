"""Typed domain models shared by every layer of the gateway."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Verdict(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    HOLD = "hold"  # paused until a human approves


class Risk(str, Enum):
    READ = "read"
    WRITE = "write"
    DESTRUCTIVE = "destructive"


class PinStatus(str, Enum):
    PINNED = "pinned"
    NEW = "new"
    CHANGED = "changed"
    REMOVED = "removed"


@dataclass(frozen=True)
class Identity:
    """An authenticated agent (or app) calling the gateway."""

    agent_id: str
    roles: tuple[str, ...]
    rate_per_minute: int = 60


@dataclass
class ToolDescriptor:
    """One MCP tool offered by an upstream server."""

    server: str
    name: str
    description: str = ""
    input_schema: dict[str, Any] = field(default_factory=lambda: {"type": "object"})
    annotations: dict[str, Any] = field(default_factory=dict)

    @property
    def qualified_name(self) -> str:
        return f"{self.server}.{self.name}"

    @property
    def declared_risk(self) -> Risk:
        """Risk from MCP tool annotations, using the spec's cautious defaults.

        MCP says destructiveHint defaults to true when a tool is not read-only,
        so a tool without annotations is treated as destructive.
        """
        hints = self.annotations or {}
        if hints.get("readOnlyHint") is True:
            return Risk.READ
        if hints.get("destructiveHint") is False:
            return Risk.WRITE
        return Risk.DESTRUCTIVE

    @classmethod
    def from_mcp(cls, server: str, tool: dict[str, Any]) -> "ToolDescriptor":
        return cls(
            server=server,
            name=str(tool["name"]),
            description=str(tool.get("description", "")),
            input_schema=dict(tool.get("inputSchema") or {"type": "object"}),
            annotations=dict(tool.get("annotations") or {}),
        )

    def to_mcp(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "name": self.qualified_name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }
        if self.annotations:
            out["annotations"] = self.annotations
        return out


@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    check: str
    reason: str
    approval_id: str | None = None
