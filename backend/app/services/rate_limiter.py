import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    """Small in-memory sliding-window limiter (per key, e.g. per client IP).

    Good enough for a single Render instance. It stops one visitor from burning
    your Groq quota; use Redis or similar if you ever run several instances.
    """

    def __init__(self, limit: int, window_seconds: int = 60, clock=time.monotonic):
        self.limit = limit
        self.window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = self._clock()

        with self._lock:
            if len(self._hits) > 10_000:
                self._prune(now)

            hits = self._hits[key]

            while hits and now - hits[0] >= self.window:
                hits.popleft()

            if len(hits) >= self.limit:
                return False

            hits.append(now)
            return True

    def _prune(self, now: float) -> None:
        for key in list(self._hits):
            hits = self._hits[key]
            while hits and now - hits[0] >= self.window:
                hits.popleft()
            if not hits:
                del self._hits[key]


def client_ip(forwarded_for: str | None, direct_host: str | None) -> str:
    """Render/Vercel sit behind a proxy, so the real client is the first X-Forwarded-For entry."""

    if forwarded_for:
        first = forwarded_for.split(",")[0].strip()
        if first:
            return first

    return direct_host or "unknown"
