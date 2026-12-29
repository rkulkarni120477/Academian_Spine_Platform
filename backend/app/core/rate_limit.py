"""Fixed-window rate limiter for authentication endpoints.

This limiter is in-process. Counters reset on restart and are not shared across
instances. That matches the single-instance envelope in ADR-007. A shared store
is required before running more than one API instance.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict


class RateLimitExceeded(Exception):
    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__("rate limit exceeded")
        self.retry_after_seconds = retry_after_seconds


class FixedWindowRateLimiter:
    def __init__(self, *, max_hits: int, window_seconds: int) -> None:
        self._max = max_hits
        self._window = window_seconds
        self._lock = threading.Lock()
        self._hits: dict[str, list[float]] = defaultdict(list)

    def check(self, key: str, *, now: float | None = None) -> None:
        """Record one attempt for ``key``; raise if the window is already full."""
        current = time.monotonic() if now is None else now
        with self._lock:
            window_start = current - self._window
            recent = [t for t in self._hits[key] if t > window_start]
            if len(recent) >= self._max:
                self._hits[key] = recent
                retry = int(recent[0] + self._window - current) + 1
                raise RateLimitExceeded(max(retry, 1))
            recent.append(current)
            self._hits[key] = recent

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()
