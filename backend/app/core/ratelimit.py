"""Small in-process sliding-window rate limiter for sensitive endpoints.

Per-process only: fine for a single Render instance. With several instances,
replace with a shared store (e.g. Redis)."""

import threading
import time
from collections import defaultdict, deque

from fastapi import Request

from app.core.errors import APIError


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: float) -> None:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window_seconds:
                q.popleft()
            if len(q) >= limit:
                retry = int(window_seconds - (now - q[0])) + 1
                raise APIError(429, "rate_limited", f"Too many requests. Try again in {retry} seconds.")
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
