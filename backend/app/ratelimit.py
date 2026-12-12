# SHARED: per-IP rate limiting. In memory: RepoRun runs one container, so one process holds the counts.
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request


def client_ip(request: Request) -> str:
    """First X-Forwarded-For hop (RepoRun's ingress sets it), else the socket address."""
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (request.client.host if request.client else "unknown")


class RateLimit:
    """At most `limit` requests per `window` seconds per IP; 429 with Retry-After beyond that."""

    def __init__(self, limit: int, window: float):
        self.limit, self.window = limit, window
        self.hits: dict[str, deque[float]] = defaultdict(deque)
        self.lock = Lock()

    def check(self, request: Request) -> None:
        ip, now = client_ip(request), time.monotonic()
        with self.lock:
            q = self.hits[ip]
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.limit:
                retry = int(self.window - (now - q[0])) + 1
                raise HTTPException(429, f"Премногу барања. Обидете се за {retry} s.",
                                    headers={"Retry-After": str(retry)})
            q.append(now)
            if len(self.hits) > 10_000:  # forget idle IPs so memory stays bounded
                for k in [k for k, v in self.hits.items() if not v]:
                    del self.hits[k]

    def reset(self) -> None:
        with self.lock:
            self.hits.clear()
