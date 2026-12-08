"""ASGI middleware that gives each request an ID and logs one line when it is finished.

The line says what was asked, how it ended, how long it took, and what the LLM cost. The ID
is on every other log line of the same request (logging_setup.py) and in the response's
X-Request-ID header, so a user's problem can be found in the logs without logging anything
about the user. The client's IP address is not logged.
"""

import logging
import time
import uuid

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.request_context import RequestUsage, current_request
from app.timing import elapsed_ms

logger = logging.getLogger(__name__)

TOKENS_PER_PRICE_UNIT = 1_000_000


class RequestLogMiddleware:
    """Log every HTTP request with its latency, tokens and estimated cost."""

    def __init__(self, app: ASGIApp, input_price_usd: float, output_price_usd: float) -> None:
        """Wrap `app`. The prices are per million tokens."""
        self.app = app
        self.input_price_usd = input_price_usd
        self.output_price_usd = output_price_usd

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Pass the request on, and log it when the response has been sent."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        usage = RequestUsage(request_id=uuid.uuid4().hex)
        # If the app fails before it answers, the server sends a 500 after this middleware.
        status_code = 500

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = usage.request_id
            await send(message)

        # Not reset afterwards: the server runs each request in a task of its own, so nothing
        # else sees this value, and the traceback it logs if the app fails carries the ID too.
        current_request.set(usage)
        started = time.perf_counter()
        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            logger.info(
                "Request finished",
                extra={
                    "method": scope["method"],
                    "path": scope["path"],
                    "status_code": status_code,
                    "latency_ms": elapsed_ms(started),
                    "llm_calls": usage.llm_calls,
                    "input_tokens": usage.input_tokens,
                    "output_tokens": usage.output_tokens,
                    "estimated_cost_usd": self._estimated_cost(usage),
                },
            )

    def _estimated_cost(self, usage: RequestUsage) -> float:
        """Tokens times the configured prices. The provider's invoice is what counts."""
        cost = (
            usage.input_tokens * self.input_price_usd + usage.output_tokens * self.output_price_usd
        )
        return round(cost / TOKENS_PER_PRICE_UNIT, 6)
