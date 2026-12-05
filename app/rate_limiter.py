from __future__ import annotations

from collections import defaultdict, deque
from threading import Lock
import time
from fastapi import HTTPException, Request, status
from app.config import settings


class SlidingWindowRateLimiter:
    def __init__(self, max_requests_per_minute: int = 120) -> None:
        self.max_requests = max_requests_per_minute
        self.window_seconds = 60.0
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, bucket_key: str, limit: int | None = None) -> None:
        effective_limit = limit if limit is not None else self.max_requests
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            q = self._buckets[bucket_key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= effective_limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please retry later.",
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter(max_requests_per_minute=settings.RATE_LIMIT_PER_MINUTE)


def enforce_rate_limit(request: Request, scope: str = "api", limit: int | None = None) -> None:
    ip = request.client.host if request.client else "unknown"
    api_key_hdr = request.headers.get("X-API-Key")
    identity = api_key_hdr[:16] if api_key_hdr else ip
    rate_limiter.check(f"{scope}:{identity}", limit=limit)