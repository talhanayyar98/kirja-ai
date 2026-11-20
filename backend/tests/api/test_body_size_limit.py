"""Tests for the middleware that refuses oversized request bodies before parsing."""

import asyncio
from collections.abc import Iterator

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from starlette.types import Message

from app.api.body_size_limit import BodySizeLimitMiddleware

LIMIT_BYTES = 10


def _app_with_limit() -> FastAPI:
    """A tiny app whose only route echoes how many body bytes it received."""
    app = FastAPI()
    app.add_middleware(BodySizeLimitMiddleware, max_body_bytes=LIMIT_BYTES)

    @app.post("/echo")
    async def echo(request: Request) -> dict[str, int]:
        return {"received": len(await request.body())}

    @app.get("/ping")
    def ping() -> dict[str, str]:
        return {"ping": "pong"}

    return app


def test_body_within_the_limit_passes() -> None:
    response = TestClient(_app_with_limit()).post("/echo", content=b"x" * LIMIT_BYTES)

    assert response.status_code == 200
    assert response.json() == {"received": LIMIT_BYTES}


def test_body_over_the_limit_is_refused_with_413() -> None:
    response = TestClient(_app_with_limit()).post("/echo", content=b"x" * (LIMIT_BYTES + 1))

    assert response.status_code == 413
    assert response.json() == {"detail": "The upload is too large."}


def test_chunked_body_without_length_is_refused_with_411() -> None:
    def chunks() -> Iterator[bytes]:
        yield b"abc"

    # A generator body makes the client send Transfer-Encoding: chunked, with no length.
    response = TestClient(_app_with_limit()).post("/echo", content=chunks())

    assert response.status_code == 411


def test_requests_without_a_body_are_not_affected() -> None:
    assert TestClient(_app_with_limit()).get("/ping").status_code == 200


def test_non_numeric_content_length_is_refused_with_400() -> None:
    # HTTP clients will not send a malformed header, so call the ASGI app directly.
    sent: list[Message] = []

    async def receive() -> Message:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: Message) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/echo",
        "headers": [(b"content-length", b"abc")],
    }
    asyncio.run(BodySizeLimitMiddleware(_app_with_limit(), LIMIT_BYTES)(scope, receive, send))

    assert sent[0]["status"] == 400
