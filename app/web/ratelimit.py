import time
from collections import defaultdict, deque


class LoginLimiter:
    """Blocks a client after too many failed logins. In-memory, so it is per web
    process (fine for a single instance; use a shared store if you ever scale out)."""

    def __init__(self, max_failures: int = 5, window_seconds: int = 900):
        self.max_failures = max_failures
        self.window = window_seconds
        self._fails: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> deque[float]:
        q = self._fails[key]
        while q and now - q[0] > self.window:
            q.popleft()
        return q

    def blocked(self, key: str, now: float | None = None) -> bool:
        return len(self._prune(key, now or time.monotonic())) >= self.max_failures

    def record_failure(self, key: str, now: float | None = None) -> None:
        now = now or time.monotonic()
        self._prune(key, now).append(now)

    def reset(self, key: str) -> None:
        self._fails.pop(key, None)


login_limiter = LoginLimiter()
