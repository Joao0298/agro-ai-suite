"""Rate limiter thread-safe por janela deslizante para o Gateway AgroLog OS."""

from __future__ import annotations

from collections import deque
import math
import threading
import time
from typing import Callable


class SlidingWindowRateLimiter:
    """Limita requisições por chave em uma janela deslizante em memória."""

    def __init__(
        self,
        max_requests: int,
        window_seconds: float = 60.0,
        *,
        clock: Callable[[], float] | None = None,
        max_keys: int = 10_000,
    ) -> None:
        self.max_requests = max(0, int(max_requests))
        self.window_seconds = max(0.1, float(window_seconds))
        self._clock = clock or time.monotonic
        self._max_keys = max(100, int(max_keys))
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def _evict_expired(self, cutoff: float) -> None:
        expired_keys = [
            key for key, dq in self._buckets.items() if not dq or dq[-1] <= cutoff
        ]
        for key in expired_keys:
            self._buckets.pop(key, None)

    def check(self, key: str) -> tuple[bool, int, int]:
        """Retorna (allowed, remaining, retry_after_seconds)."""
        if self.max_requests <= 0:
            return True, -1, 0

        now = self._clock()
        cutoff = now - self.window_seconds
        safe_key = (key or "anonymous").strip() or "anonymous"

        with self._lock:
            if len(self._buckets) > self._max_keys:
                self._evict_expired(cutoff)
            dq = self._buckets.get(safe_key)
            if dq is None:
                dq = deque()
                self._buckets[safe_key] = dq
            while dq and dq[0] <= cutoff:
                dq.popleft()

            if len(dq) >= self.max_requests:
                retry_after = max(1, int(math.ceil((dq[0] + self.window_seconds) - now)))
                return False, 0, retry_after

            dq.append(now)
            remaining = max(0, self.max_requests - len(dq))
            return True, remaining, 0
