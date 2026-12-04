"""ASGI middleware that limits how often one client may use the expensive endpoints.

An uploaded letter costs seconds of OCR and a paid LLM call, and a question or a draft costs
a paid call. Without a limit, one script could use up the server and the LLM budget.

A middleware rather than a FastAPI dependency, because FastAPI reads the whole request body
before it runs any dependency, and a refused upload should not be received first.

Requests are counted per client in windows of one minute, and all counts are dropped when
a new window starts. Two consequences, both accepted for simplicity: around the change of
windows a client can make up to twice the limit within a minute, and the counts are per
process, so several workers would each allow the full limit. The IP addresses exist only in
these counts, in memory, and are never logged.
"""

import math
import time
from collections import Counter
from collections.abc import Callable

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

LIMITED_PATHS = frozenset({"/letters/analyze", "/chat", "/actions/reply-draft"})
WINDOW_SECONDS = 60


class RateLimitMiddleware:
    """Refuse a client's requests to LIMITED_PATHS above `max_requests` per minute, together."""

    def __init__(
        self, app: ASGIApp, max_requests: int, clock: Callable[[], float] = time.monotonic
    ) -> None:
        """Wrap `app`. Tests pass their own clock."""
        self.app = app
        self.max_requests = max_requests
        self.clock = clock
        self.window_start = clock()
        self.requests_by_client: Counter[str] = Counter()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Answer 429, or pass the request on unchanged."""
        if scope["type"] == "http" and scope["path"] in LIMITED_PATHS:
            retry_after = self._seconds_to_wait(_client_address(scope))
            if retry_after is not None:
                response = JSONResponse(
                    {"detail": "Too many requests. Wait a minute and try again."},
                    status_code=429,
                    headers={"Retry-After": str(retry_after)},
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)

    def _seconds_to_wait(self, client: str) -> int | None:
        """Count one request. None if it is allowed, else the seconds until the next window.

        Middleware runs on the event loop's single thread, so the counts need no lock.
        """
        now = self.clock()
        if now - self.window_start >= WINDOW_SECONDS:
            self.window_start = now
            self.requests_by_client.clear()
        self.requests_by_client[client] += 1
        if self.requests_by_client[client] <= self.max_requests:
            return None
        return math.ceil(self.window_start + WINDOW_SECONDS - now)


def _client_address(scope: Scope) -> str:
    """The client's IP address. Behind a reverse proxy, uvicorn must be told to trust the
    proxy's headers (FORWARDED_ALLOW_IPS), or every user looks like the proxy."""
    client = scope.get("client")
    return client[0] if client else "unknown"
