from __future__ import annotations

from collections import defaultdict, deque
import math
from threading import Lock
import time
from typing import Optional
from fastapi import HTTPException, Request, status
from app.config import settings


def get_client_ip(request: Request) -> str:
    """Return client IP, honoring X-Forwarded-For only when explicitly enabled."""
    trust_proxy = bool(getattr(settings, "TRUST_PROXY_HEADERS", False))
    if trust_proxy:
        forwarded_for = request.headers.get("x-forwarded-for", "")
        if forwarded_for:
            first_ip = forwarded_for.split(",")[0].strip()
            if first_ip:
                return first_ip
    return request.client.host if request.client and request.client.host else "unknown"


class SlidingWindowRateLimiter:
    def __init__(self, max_requests_per_minute: int = 120, window_seconds: float = 60.0) -> None:
        self.max_requests = max_requests_per_minute
        self.window_seconds = float(window_seconds)
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, bucket_key: str, limit: Optional[int] = None) -> None:
        effective_limit = limit if limit is not None else self.max_requests
        if effective_limit <= 0:
            return

        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            q = self._buckets[bucket_key]
            while q and q[0] <= cutoff:
                q.popleft()

            if len(q) >= effective_limit:
                oldest = q[0]
                retry_after = max(1, int(math.ceil(self.window_seconds - (now - oldest))))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please retry later.",
                    headers={"Retry-After": str(retry_after)},
                )

            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter(
    max_requests_per_minute=int(getattr(settings, "RATE_LIMIT_PER_MINUTE", 120))
)


def enforce_rate_limit(
    request: Request,
    scope: str = "api",
    limit: Optional[int] = None,
    extra_key: str = "",
) -> None:
    ip = get_client_ip(request)
    api_key_hdr = request.headers.get("X-API-Key", "").strip()
    identity = api_key_hdr[:16] if api_key_hdr else ip
    suffix = f":{extra_key.strip()}" if extra_key.strip() else ""
    rate_limiter.check(f"{scope}:{identity}{suffix}", limit=limit)


def enforce_auth_rate_limit(request: Request, action: str = "login", limit: int = 10) -> None:
    """Stricter per-IP throttle for login and OTP endpoints."""
    ip = get_client_ip(request)
    rate_limiter.check(f"auth:{action}:{ip}", limit=limit)


def enforce_verify_rate_limit(request: Request, license_key: str = "", limit: int = 60) -> None:
    """Rate limit license verification by client IP and optional license key prefix."""
    ip = get_client_ip(request)
    key_part = license_key.strip().upper()[:24] if license_key else "anon"
    rate_limiter.check(f"verify:{ip}:{key_part}", limit=limit)