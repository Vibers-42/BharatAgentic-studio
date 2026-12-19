"""Task 1 (R3): the per-link rate limiter, with a fake clock so the test is instant and exact."""

from app.share import RateLimiter, new_slug


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_allows_up_to_the_limit_then_429_until_the_window_moves():
    clock = Clock()
    limiter = RateLimiter(window=60, clock=clock)
    assert all(limiter.allow(1, 30)[0] for _ in range(30))
    allowed, retry = limiter.allow(1, 30)
    assert not allowed and 1 <= retry <= 61
    clock.t += 30
    assert not limiter.allow(1, 30)[0]          # still 30 requests in the last minute
    clock.t += 31
    assert limiter.allow(1, 30) == (True, 0)    # the first requests left the window


def test_links_are_limited_separately_and_forget_resets():
    limiter = RateLimiter(window=60, clock=Clock())
    assert limiter.allow(1, 1)[0] and not limiter.allow(1, 1)[0]
    assert limiter.allow(2, 1)[0]               # another link has its own budget
    limiter.forget(1)
    assert limiter.allow(1, 1)[0]


def test_slugs_are_long_random_and_url_safe():
    slugs = {new_slug() for _ in range(200)}
    assert len(slugs) == 200
    assert all(len(s) >= 20 and s.replace("-", "").replace("_", "").isalnum() for s in slugs)
