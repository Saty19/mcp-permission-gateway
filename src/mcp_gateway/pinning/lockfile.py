"""Tool-manifest pinning: detect tools that change after review ("rug pulls")."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Iterable

from ..domain.models import PinStatus, ToolDescriptor

LOCK_VERSION = 1


def fingerprint(tool: ToolDescriptor) -> str:
    """SHA-256 over the parts of a tool that the model reads or relies on."""
    canonical = json.dumps(
        {
            "name": tool.name,
            "description": tool.description,
            "inputSchema": tool.input_schema,
            "annotations": tool.annotations,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ToolLock:
    def __init__(self, pins: dict[str, str] | None = None):
        self.pins: dict[str, str] = dict(pins or {})

    @classmethod
    def from_tools(cls, tools: Iterable[ToolDescriptor]) -> "ToolLock":
        return cls({t.qualified_name: fingerprint(t) for t in tools})

    @classmethod
    def load(cls, path: str | Path) -> "ToolLock":
        path = Path(path)
        if not path.exists():
            return cls()
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("version") != LOCK_VERSION:
            raise ValueError(f"unsupported lockfile version: {data.get('version')}")
        return cls({str(k): str(v) for k, v in data.get("tools", {}).items()})

    def save(self, path: str | Path) -> None:
        payload = {"version": LOCK_VERSION, "tools": dict(sorted(self.pins.items()))}
        Path(path).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    def check(self, tools: Iterable[ToolDescriptor]) -> dict[str, PinStatus]:
        status: dict[str, PinStatus] = {}
        for tool in tools:
            name = tool.qualified_name
            if name not in self.pins:
                status[name] = PinStatus.NEW
            elif self.pins[name] != fingerprint(tool):
                status[name] = PinStatus.CHANGED
            else:
                status[name] = PinStatus.PINNED
        for name in self.pins:
            status.setdefault(name, PinStatus.REMOVED)
        return status
