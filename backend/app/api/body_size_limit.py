"""ASGI middleware that refuses request bodies over a size limit before anything reads them.

Why it is needed: FastAPI parses a multipart upload completely before the endpoint
runs, and Starlette's parser writes file parts to a temporary file with no size cap
(verified in starlette 1.10 formparsers.py: max_part_size only applies to plain form
fields). A size check inside the endpoint would therefore come after an arbitrarily
large upload had already been buffered. Checking Content-Length here stops it first.

A body without Content-Length (chunked transfer) is refused with 411, because its size
cannot be known up front. When Content-Length is present, the HTTP server (uvicorn)
frames the body by it, so the application never receives more bytes than declared.
"""

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

_METHODS_WITH_BODY = frozenset({"POST", "PUT", "PATCH"})


class BodySizeLimitMiddleware:
    """Reject POST/PUT/PATCH requests whose declared body size exceeds `max_body_bytes`."""

    def __init__(self, app: ASGIApp, max_body_bytes: int) -> None:
        """Wrap `app`, allowing request bodies of at most `max_body_bytes`."""
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Answer with an error response, or pass the request on unchanged."""
        if scope["type"] != "http" or scope["method"] not in _METHODS_WITH_BODY:
            await self.app(scope, receive, send)
            return

        rejection = self._rejection_for(Headers(scope=scope))
        if rejection is None:
            await self.app(scope, receive, send)
            return
        await rejection(scope, receive, send)

    def _rejection_for(self, headers: Headers) -> JSONResponse | None:
        """Return the error response for these headers, or None if the body is acceptable."""
        content_length = headers.get("content-length")
        if content_length is None:
            if "transfer-encoding" in headers:
                return _error(411, "Uploads must declare their size (Content-Length header).")
            # Neither header means the request has no body at all.
            return None
        if not content_length.isdigit():
            return _error(400, "The Content-Length header is not a valid number.")
        if int(content_length) > self.max_body_bytes:
            return _error(413, "The upload is too large.")
        return None


def _error(status_code: int, message: str) -> JSONResponse:
    """An error in the same {"detail": ...} shape FastAPI uses for its own errors."""
    return JSONResponse({"detail": message}, status_code=status_code)
