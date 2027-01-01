"""The gateway: authenticates agents and runs every MCP request through the checks."""
from __future__ import annotations

import threading
from typing import Any, Iterable

from .. import __version__
from ..approvals.store import ApprovalStore
from ..audit.log import AuditLog
from ..domain.models import Decision, Identity, PinStatus, ToolDescriptor, Verdict
from ..identity.keys import KeyStore
from ..pinning.lockfile import ToolLock
from ..pinning.scanner import Finding, scan_tool
from ..policy.engine import PolicyEngine
from ..policy.schema import validate
from ..ratelimit.bucket import RateLimiter
from ..upstream.base import Upstream, UpstreamError
from .jsonrpc import (
    APPROVAL_REQUIRED,
    FORBIDDEN,
    INVALID_PARAMS,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    RATE_LIMITED,
    UPSTREAM_ERROR,
    error_response,
    result_response,
)

PROTOCOL_VERSION = "2025-06-18"

_PIN_REASONS = {
    PinStatus.NEW: "tool is new and not pinned yet; review it and pin",
    PinStatus.CHANGED: "tool manifest changed since it was pinned; review and re-pin",
    PinStatus.REMOVED: "tool was removed upstream",
}


class Unauthorized(Exception):
    """No valid API key. Transports map this to HTTP 401."""


class Gateway:
    def __init__(
        self,
        upstreams: Iterable[Upstream],
        policy: PolicyEngine,
        keystore: KeyStore,
        lock: ToolLock | None = None,
        approvals: ApprovalStore | None = None,
        audit: AuditLog | None = None,
        limiter: RateLimiter | None = None,
    ):
        self.upstreams: dict[str, Upstream] = {u.name: u for u in upstreams}
        self.policy = policy
        self.keystore = keystore
        self.lock = lock or ToolLock()
        self.approvals = approvals or ApprovalStore()
        self.audit = audit or AuditLog()
        self.limiter = limiter or RateLimiter()
        self._tools: dict[str, ToolDescriptor] = {}
        self._status: dict[str, PinStatus] = {}
        self._findings: dict[str, list[Finding]] = {}
        self._mutex = threading.RLock()

    # ---- tool inventory -------------------------------------------------
    def refresh(self) -> dict[str, PinStatus]:
        """Re-read every upstream's tools, then re-check pins and the poisoning scan."""
        with self._mutex:
            tools: dict[str, ToolDescriptor] = {}
            for upstream in self.upstreams.values():
                for tool in upstream.list_tools():
                    tools[tool.qualified_name] = tool
            self._tools = tools
            self._status = self.lock.check(tools.values())
            self._findings = {name: f for name, t in tools.items() if (f := scan_tool(t))}
            return dict(self._status)

    def pin_current(self) -> ToolLock:
        """Pin the current manifests (call after a human reviewed them)."""
        with self._mutex:
            self.lock = ToolLock.from_tools(self._tools.values())
            self._status = self.lock.check(self._tools.values())
            return self.lock

    def replace_upstream(self, upstream: Upstream) -> dict[str, PinStatus]:
        with self._mutex:
            old = self.upstreams.get(upstream.name)
            self.upstreams[upstream.name] = upstream
            if old is not None and old is not upstream:
                old.close()
            return self.refresh()

    def close(self) -> None:
        for upstream in self.upstreams.values():
            upstream.close()

    @property
    def tools(self) -> dict[str, ToolDescriptor]:
        return dict(self._tools)

    @property
    def findings(self) -> dict[str, list[Finding]]:
        return {k: list(v) for k, v in self._findings.items()}

    def quarantine_reason(self, name: str) -> tuple[str, str] | None:
        status = self._status.get(name)
        if status is not PinStatus.PINNED:
            return ("pinning", _PIN_REASONS.get(status, "tool is not pinned") if status else "tool is not pinned")
        if name in self._findings:
            rules = ", ".join(sorted({f.rule for f in self._findings[name]}))
            return ("tool-scan", f"tool description failed the poisoning scan ({rules})")
        return None

    def visible_tools(self, identity: Identity) -> list[ToolDescriptor]:
        return [t for name, t in sorted(self._tools.items()) if self.quarantine_reason(name) is None and self.policy.in_scope(identity, t)]

    # ---- request handling -----------------------------------------------
    def handle(self, bearer: str | None, request: Any) -> dict[str, Any] | None:
        with self._mutex:
            identity = self.keystore.authenticate(bearer)
            method = request.get("method") if isinstance(request, dict) else None
            if identity is None:
                self.audit.record(agent=None, method=method if isinstance(method, str) else None, tool=None,
                                  verdict=Verdict.DENY.value, check="auth", reason="missing or invalid API key")
                raise Unauthorized()
            if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(method, str):
                rid = request.get("id") if isinstance(request, dict) else None
                return error_response(rid, INVALID_REQUEST, "Invalid Request")
            if "id" not in request:
                return None  # notification: nothing to answer
            rid = request["id"]
            params = request.get("params") or {}
            if not isinstance(params, dict):
                return error_response(rid, INVALID_PARAMS, "params must be an object")
            if method == "initialize":
                return result_response(rid, {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "mcp-permission-gateway", "version": __version__},
                })
            if method == "ping":
                return result_response(rid, {})
            if method == "tools/list":
                tools = self.visible_tools(identity)
                self.audit.record(agent=identity.agent_id, method=method, tool=None, verdict=Verdict.ALLOW.value,
                                  check="list", reason=f"{len(tools)} of {len(self._tools)} tools visible")
                return result_response(rid, {"tools": [t.to_mcp() for t in tools]})
            if method == "tools/call":
                return self._call(identity, rid, params)
            return error_response(rid, METHOD_NOT_FOUND, f"Method not found: {method}")

    def decide(self, identity: Identity, name: str, arguments: dict[str, Any], approval_id: str | None = None) -> Decision:
        """Run the ordered checks. The first failing check decides."""
        if not self.limiter.allow(identity):
            return Decision(Verdict.DENY, "rate-limit", f"rate limit of {identity.rate_per_minute} calls/minute exceeded")
        tool = self._tools.get(name)
        if tool is None or not self.policy.in_scope(identity, tool):
            return Decision(Verdict.DENY, "scope", "tool not permitted for this agent (default deny)")
        quarantine = self.quarantine_reason(name)
        if quarantine:
            return Decision(Verdict.DENY, *quarantine)
        errors = validate(arguments, tool.input_schema, strict=self.policy.reject_unknown_arguments)
        if errors:
            return Decision(Verdict.DENY, "schema", "; ".join(errors))
        errors = self.policy.check_arguments(tool, arguments)
        if errors:
            return Decision(Verdict.DENY, "arguments", "; ".join(errors))
        if self.policy.requires_approval(tool):
            if approval_id and self.approvals.consume(approval_id, identity.agent_id, name, arguments):
                return Decision(Verdict.ALLOW, "approval", f"approved by a human ({approval_id})", approval_id)
            req = self.approvals.request(identity.agent_id, name, arguments)
            return Decision(Verdict.HOLD, "approval", f"{self.policy.risk_of(tool).value} tool needs human approval", req.id)
        return Decision(Verdict.ALLOW, "policy", f"in scope for role(s): {', '.join(identity.roles)}")

    def _call(self, identity: Identity, rid: Any, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        arguments = params.get("arguments", {})
        meta = params.get("_meta") or {}
        approval_id = meta.get("approvalId") if isinstance(meta, dict) else None
        if not isinstance(name, str) or not isinstance(arguments, dict):
            return error_response(rid, INVALID_PARAMS, "tools/call needs a string name and object arguments")
        decision = self.decide(identity, name, arguments, approval_id if isinstance(approval_id, str) else None)
        self.audit.record(agent=identity.agent_id, method="tools/call", tool=name, verdict=decision.verdict.value,
                          check=decision.check, reason=decision.reason, arg_keys=sorted(arguments), approval_id=decision.approval_id)
        data = {"check": decision.check, "reason": decision.reason}
        if decision.verdict is Verdict.DENY:
            code = RATE_LIMITED if decision.check == "rate-limit" else FORBIDDEN
            return error_response(rid, code, "Denied by gateway policy", data)
        if decision.verdict is Verdict.HOLD:
            return error_response(rid, APPROVAL_REQUIRED, "Human approval required", {**data, "approvalId": decision.approval_id})
        tool = self._tools[name]
        try:
            result = self.upstreams[tool.server].call_tool(tool.name, arguments)
        except UpstreamError as exc:
            self.audit.record(agent=identity.agent_id, method="tools/call", tool=name, verdict="error",
                              check="upstream", reason=str(exc)[:200], arg_keys=sorted(arguments))
            return error_response(rid, UPSTREAM_ERROR, "Upstream tool failed")
        return result_response(rid, result)
