# SHARED: per-IP rate limiting. In memory: RepoRun runs one container, so one process holds the counts.
import os
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request

# Proxies we trust in front of the app: RepoRun's Traefik ingress = 1. Each one appends the address it saw
# to X-Forwarded-For, so only the last TRUSTED_PROXY_HOPS entries are real; everything to their left
# was written by the client and can be anything.
TRUSTED_PROXY_HOPS = int(os.environ.get("TRUSTED_PROXY_HOPS", 1))


def client_ip(request: Request) -> str:
    """The address our own proxy saw: the TRUSTED_PROXY_HOPS-th X-Forwarded-For entry from the right.

    Never the first entry: a client sending "X-Forwarded-For: 1.2.3.4" would get a fresh limit per request.
    Without the header (local run, tests) -> the socket address."""
    hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
    if hops and TRUSTED_PROXY_HOPS > 0:
        return hops[-min(TRUSTED_PROXY_HOPS, len(hops))]
    return request.client.host if request.client else "unknown"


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
