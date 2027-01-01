"""Role-based tool permissions, risk classes and argument rules (default deny)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from typing import Any

from ..domain.models import Identity, Risk, ToolDescriptor

ALLOWED_CONSTRAINTS = {"max", "min", "enum", "max_length", "pattern"}


@dataclass
class RoleScope:
    allow: list[str] = field(default_factory=list)
    deny: list[str] = field(default_factory=list)


class PolicyEngine:
    def __init__(
        self,
        roles: dict[str, RoleScope],
        approval_required_for: set[Risk] | None = None,
        argument_rules: dict[str, dict[str, dict[str, Any]]] | None = None,
        risk_overrides: dict[str, Risk] | None = None,
        reject_unknown_arguments: bool = True,
    ):
        self.roles = roles
        self.approval_required_for = approval_required_for if approval_required_for is not None else {Risk.DESTRUCTIVE}
        self.argument_rules = argument_rules or {}
        self.risk_overrides = risk_overrides or {}
        self.reject_unknown_arguments = reject_unknown_arguments

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PolicyEngine":
        roles = {
            str(name): RoleScope(allow=[str(p) for p in (r or {}).get("allow", [])], deny=[str(p) for p in (r or {}).get("deny", [])])
            for name, r in (data.get("roles") or {}).items()
        }
        approval = {Risk(str(x)) for x in data.get("approval_required_for", ["destructive"])}
        rules: dict[str, dict[str, dict[str, Any]]] = {}
        for pattern, per_arg in (data.get("argument_rules") or {}).items():
            rules[str(pattern)] = {}
            for arg, constraints in (per_arg or {}).items():
                unknown = set(constraints or {}) - ALLOWED_CONSTRAINTS
                if unknown:
                    raise ValueError(f"argument_rules.{pattern}.{arg}: unknown constraint(s) {sorted(unknown)}")
                if "pattern" in constraints:
                    re.compile(constraints["pattern"])
                rules[str(pattern)][str(arg)] = dict(constraints)
        overrides = {str(p): Risk(str(r)) for p, r in (data.get("risk_overrides") or {}).items()}
        return cls(roles, approval, rules, overrides, bool(data.get("reject_unknown_arguments", True)))

    def risk_of(self, tool: ToolDescriptor) -> Risk:
        for pattern, risk in self.risk_overrides.items():
            if fnmatchcase(tool.qualified_name, pattern):
                return risk
        return tool.declared_risk

    def in_scope(self, identity: Identity, tool: ToolDescriptor) -> bool:
        """Default deny: a deny pattern in any role wins over every allow."""
        name = tool.qualified_name
        allowed = False
        for role in identity.roles:
            scope = self.roles.get(role)
            if scope is None:
                continue
            if any(fnmatchcase(name, p) for p in scope.deny):
                return False
            if any(fnmatchcase(name, p) for p in scope.allow):
                allowed = True
        return allowed

    def requires_approval(self, tool: ToolDescriptor) -> bool:
        return self.risk_of(tool) in self.approval_required_for

    def check_arguments(self, tool: ToolDescriptor, arguments: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        for pattern, per_arg in self.argument_rules.items():
            if not fnmatchcase(tool.qualified_name, pattern):
                continue
            for arg, c in per_arg.items():
                if arg not in arguments:
                    continue
                value = arguments[arg]
                is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
                if "max" in c and is_number and value > c["max"]:
                    errors.append(f"{arg}={value} exceeds max {c['max']}")
                if "min" in c and is_number and value < c["min"]:
                    errors.append(f"{arg}={value} is below min {c['min']}")
                if "enum" in c and value not in c["enum"]:
                    errors.append(f"{arg} must be one of {c['enum']}")
                if "max_length" in c and isinstance(value, str) and len(value) > c["max_length"]:
                    errors.append(f"{arg} is longer than {c['max_length']} characters")
                if "pattern" in c and isinstance(value, str) and not re.fullmatch(c["pattern"], value):
                    errors.append(f"{arg} does not match the allowed pattern")
        return errors
