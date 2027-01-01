"""Structured JSONL audit trail. Stores argument names, never argument values."""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class AuditLog:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else None
        self.records: list[dict[str, Any]] = []

    def record(self, **fields: Any) -> dict[str, Any]:
        rec = {"ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), **fields}
        self.records.append(rec)
        if self.path:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, sort_keys=True) + "\n")
        return rec

    def counts(self, method: str | None = "tools/call") -> Counter:
        return Counter(r["verdict"] for r in self.records if method is None or r.get("method") == method)
