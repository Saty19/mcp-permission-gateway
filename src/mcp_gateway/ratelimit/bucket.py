"""Per-agent token-bucket rate limiting for tool calls."""
from __future__ import annotations

import time
from typing import Callable

from ..domain.models import Identity


class RateLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._buckets: dict[str, tuple[float, float]] = {}

    def allow(self, identity: Identity) -> bool:
        capacity = float(identity.rate_per_minute)
        now = self._clock()
        tokens, last = self._buckets.get(identity.agent_id, (capacity, now))
        tokens = min(capacity, tokens + (now - last) * capacity / 60.0)
        if tokens >= 1.0:
            self._buckets[identity.agent_id] = (tokens - 1.0, now)
            return True
        self._buckets[identity.agent_id] = (tokens, now)
        return False
