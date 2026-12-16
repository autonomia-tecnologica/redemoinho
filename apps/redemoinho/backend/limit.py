"""Limite de pedidos de enrollment por IP: o enrollment é anônimo, então tem teto."""

from __future__ import annotations

import threading
import time

ENROLL_WINDOW = 60.0


class RateLimiter:
    """Janela fixa por IP: o enrollment é anônimo, então tem teto."""

    def __init__(self, limit: int, window: float = ENROLL_WINDOW):
        self.limit = limit
        self.window = window
        self._seen: dict[str, tuple[float, int]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        if self.limit <= 0:
            return True
        now = time.monotonic()
        with self._lock:
            start, count = self._seen.get(key, (now, 0))
            if now - start >= self.window:
                start, count = now, 0
            if count >= self.limit:
                self._seen[key] = (start, count)
                return False
            self._seen[key] = (start, count + 1)
            return True
