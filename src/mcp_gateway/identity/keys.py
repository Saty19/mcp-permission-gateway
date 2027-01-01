"""Agent identities backed by hashed API keys (plaintext keys are never stored)."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Any, Iterable

from ..domain.models import Identity

HASH_PREFIX = "sha256:"


def hash_key(key: str) -> str:
    return HASH_PREFIX + hashlib.sha256(key.encode("utf-8")).hexdigest()


def generate_key(prefix: str = "mgw") -> str:
    return f"{prefix}_{secrets.token_urlsafe(32)}"


def parse_bearer(header: str | None) -> str | None:
    if not header:
        return None
    scheme, _, token = header.strip().partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        return None
    return token


class KeyStore:
    """Maps API-key hashes to agent identities."""

    def __init__(self, entries: Iterable[dict[str, Any]]):
        self._entries: list[tuple[str, Identity]] = []
        seen_ids: set[str] = set()
        seen_hashes: set[str] = set()
        for entry in entries:
            agent = str(entry["agent_id"])
            key_hash = str(entry["key_hash"])
            if not key_hash.startswith(HASH_PREFIX) or len(key_hash) != len(HASH_PREFIX) + 64:
                raise ValueError(f"{agent}: key_hash must be 'sha256:<64 hex chars>'")
            if agent in seen_ids:
                raise ValueError(f"duplicate agent_id: {agent}")
            if key_hash in seen_hashes:
                raise ValueError(f"{agent}: key hash is reused by another agent")
            rate = int(entry.get("rate_per_minute", 60))
            if rate < 1:
                raise ValueError(f"{agent}: rate_per_minute must be >= 1")
            seen_ids.add(agent)
            seen_hashes.add(key_hash)
            roles = tuple(str(r) for r in (entry.get("roles") or ()))
            self._entries.append((key_hash, Identity(agent, roles, rate)))

    @property
    def agents(self) -> list[Identity]:
        return [identity for _, identity in self._entries]

    def authenticate(self, token: str | None) -> Identity | None:
        if not token:
            return None
        candidate = hash_key(token)
        match = None
        for key_hash, identity in self._entries:  # compare against every entry, constant time each
            if hmac.compare_digest(key_hash, candidate):
                match = identity
        return match
