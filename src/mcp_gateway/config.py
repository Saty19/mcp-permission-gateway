"""Load gateway.yaml and wire the layers together."""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .audit.log import AuditLog
from .gateway.core import Gateway
from .identity.keys import KeyStore
from .pinning.lockfile import ToolLock
from .policy.engine import PolicyEngine
from .upstream.stdio import StdioUpstream


class ConfigError(ValueError):
    pass


@dataclass
class UpstreamConfig:
    name: str
    command: list[str]
    env: dict[str, str] = field(default_factory=dict)


@dataclass
class GatewayConfig:
    base_dir: Path
    upstreams: list[UpstreamConfig]
    identities: list[dict[str, Any]]
    policy: dict[str, Any]
    lockfile: Path | None = None
    audit_log: Path | None = None


def load_config(path: str | Path) -> GatewayConfig:
    path = Path(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    base = path.resolve().parent
    upstreams: list[UpstreamConfig] = []
    names: set[str] = set()
    for item in data.get("upstreams") or []:
        name = str(item.get("name", ""))
        if not name or "." in name or name in names:
            raise ConfigError(f"upstream name must be unique, non-empty and contain no '.': {name!r}")
        names.add(name)
        command = [sys.executable if str(a) == "{python}" else str(a) for a in item.get("command") or []]
        if not command:
            raise ConfigError(f"upstream {name}: command is required")
        upstreams.append(UpstreamConfig(name, command, {str(k): str(v) for k, v in (item.get("env") or {}).items()}))
    policy = data.get("policy") or {}
    roles = set((policy.get("roles") or {}).keys())
    identities = list(data.get("identities") or [])
    for ident in identities:
        for role in ident.get("roles") or []:
            if role not in roles:
                raise ConfigError(f"identity {ident.get('agent_id')} uses unknown role {role!r}")
    try:
        PolicyEngine.from_dict(policy)
        KeyStore(identities)
    except (ValueError, KeyError) as exc:
        raise ConfigError(str(exc)) from exc
    lockfile = base / data["lockfile"] if data.get("lockfile") else None
    audit_log = base / data["audit_log"] if data.get("audit_log") else None
    return GatewayConfig(base, upstreams, identities, policy, lockfile, audit_log)


def build_gateway(cfg: GatewayConfig, *, lock: ToolLock | None = None, audit_path: str | Path | None = None, env_overrides: dict[str, dict[str, str]] | None = None) -> Gateway:
    started: list[StdioUpstream] = []
    try:
        for u in cfg.upstreams:
            env = {**u.env, **((env_overrides or {}).get(u.name, {}))}
            started.append(StdioUpstream(u.name, u.command, env=env, cwd=cfg.base_dir).start())
    except Exception:
        for up in started:
            up.close()
        raise
    if lock is None:
        lock = ToolLock.load(cfg.lockfile) if cfg.lockfile else ToolLock()
    gateway = Gateway(
        started,
        PolicyEngine.from_dict(cfg.policy),
        KeyStore(cfg.identities),
        lock=lock,
        audit=AuditLog(audit_path or cfg.audit_log),
    )
    gateway.refresh()
    return gateway
