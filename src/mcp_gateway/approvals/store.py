"""Single-use human approvals, bound to the exact agent, tool and arguments."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any


def args_digest(arguments: dict[str, Any]) -> str:
    canonical = json.dumps(arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class ApprovalRequest:
    id: str
    agent_id: str
    tool: str
    args_digest: str
    status: str = "pending"  # pending | approved | rejected | used
    decided_by: str | None = None


class ApprovalStore:
    def __init__(self) -> None:
        self._requests: dict[str, ApprovalRequest] = {}
        self._counter = 0

    def request(self, agent_id: str, tool: str, arguments: dict[str, Any]) -> ApprovalRequest:
        digest = args_digest(arguments)
        for req in self._requests.values():
            if req.status == "pending" and (req.agent_id, req.tool, req.args_digest) == (agent_id, tool, digest):
                return req
        self._counter += 1
        req = ApprovalRequest(f"apr-{self._counter:04d}", agent_id, tool, digest)
        self._requests[req.id] = req
        return req

    def get(self, approval_id: str) -> ApprovalRequest:
        return self._requests[approval_id]

    def pending(self) -> list[ApprovalRequest]:
        return [r for r in self._requests.values() if r.status == "pending"]

    def _decide(self, approval_id: str, approver: str, status: str) -> ApprovalRequest:
        req = self._requests[approval_id]
        if req.status != "pending":
            raise ValueError(f"{approval_id} is already {req.status}")
        if not approver:
            raise ValueError("approver is required")
        req.status = status
        req.decided_by = approver
        return req

    def approve(self, approval_id: str, approver: str) -> ApprovalRequest:
        return self._decide(approval_id, approver, "approved")

    def reject(self, approval_id: str, approver: str) -> ApprovalRequest:
        return self._decide(approval_id, approver, "rejected")

    def consume(self, approval_id: str, agent_id: str, tool: str, arguments: dict[str, Any]) -> bool:
        req = self._requests.get(approval_id)
        if req is None or req.status != "approved":
            return False
        if (req.agent_id, req.tool, req.args_digest) != (agent_id, tool, args_digest(arguments)):
            return False
        req.status = "used"
        return True
