from mcp_gateway.domain.models import Identity
from mcp_gateway.ratelimit.bucket import RateLimiter

from conftest import FakeClock


def test_allows_up_to_capacity_then_denies():
    limiter = RateLimiter(FakeClock())
    agent = Identity("a", (), rate_per_minute=3)
    assert [limiter.allow(agent) for _ in range(4)] == [True, True, True, False]


def test_refills_over_time():
    clock = FakeClock()
    limiter = RateLimiter(clock)
    agent = Identity("a", (), rate_per_minute=60)
    for _ in range(60):
        assert limiter.allow(agent)
    assert not limiter.allow(agent)
    clock.now += 1.0  # 60/min refills one token per second
    assert limiter.allow(agent)


def test_buckets_are_per_agent():
    limiter = RateLimiter(FakeClock())
    a, b = Identity("a", (), 1), Identity("b", (), 1)
    assert limiter.allow(a) and not limiter.allow(a)
    assert limiter.allow(b)
