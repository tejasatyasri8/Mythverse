from app.services.rate_limiter import RateLimiter, client_ip


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_allows_up_to_the_limit_then_blocks():
    limiter = RateLimiter(limit=3, window_seconds=60, clock=FakeClock())

    assert [limiter.allow("1.1.1.1") for _ in range(4)] == [True, True, True, False]


def test_limit_is_per_key():
    limiter = RateLimiter(limit=1, window_seconds=60, clock=FakeClock())

    assert limiter.allow("a") is True
    assert limiter.allow("b") is True
    assert limiter.allow("a") is False


def test_window_slides_forward():
    clock = FakeClock()
    limiter = RateLimiter(limit=1, window_seconds=60, clock=clock)

    assert limiter.allow("a") is True
    assert limiter.allow("a") is False

    clock.now = 61
    assert limiter.allow("a") is True


def test_client_ip_prefers_first_forwarded_address():
    assert client_ip("203.0.113.5, 10.0.0.1", "10.0.0.1") == "203.0.113.5"


def test_client_ip_falls_back_to_direct_host_then_unknown():
    assert client_ip(None, "10.0.0.1") == "10.0.0.1"
    assert client_ip("", None) == "unknown"
