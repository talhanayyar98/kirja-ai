"""Tests for the per-client rate limit on the expensive endpoints."""

from dataclasses import dataclass

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.rate_limit import LIMITED_PATHS, RateLimitMiddleware
from tests.constants import ALLOWED_ORIGIN

MAX_REQUESTS = 2


@dataclass
class _Clock:
    """A clock that only moves when a test says so."""

    now: float = 1000.0

    def __call__(self) -> float:
        return self.now


def _app(clock: _Clock) -> FastAPI:
    """A tiny app with one limited and one unlimited route."""
    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, max_requests=MAX_REQUESTS, clock=clock)

    @app.post("/chat")
    def chat() -> str:
        return "answer"

    @app.get("/health")
    def health() -> str:
        return "ok"

    return app


def test_requests_over_the_limit_are_refused_until_the_next_minute() -> None:
    clock = _Clock()
    client = TestClient(_app(clock))
    assert [client.post("/chat").status_code for _ in range(3)] == [200, 200, 429]

    clock.now += 45
    refused = client.post("/chat")
    assert refused.status_code == 429
    assert refused.headers["Retry-After"] == "15"
    assert refused.json() == {"detail": "Too many requests. Wait a minute and try again."}

    clock.now += 15
    assert client.post("/chat").status_code == 200


def test_clients_are_counted_separately() -> None:
    app = _app(_Clock())
    first = TestClient(app, client=("192.0.2.1", 50000))
    second = TestClient(app, client=("192.0.2.2", 50000))
    assert [first.post("/chat").status_code for _ in range(3)] == [200, 200, 429]
    assert second.post("/chat").status_code == 200


def test_other_endpoints_are_not_limited() -> None:
    client = TestClient(_app(_Clock()))
    assert {client.get("/health").status_code for _ in range(5)} == {200}


def test_every_limited_path_is_a_real_endpoint(app: FastAPI) -> None:
    # A renamed endpoint would otherwise silently lose its limit.
    assert set(app.openapi()["paths"]) >= LIMITED_PATHS


def test_the_browser_can_read_the_refusal(client: TestClient) -> None:
    # An invalid body is enough: it is counted before it is read.
    responses = [
        client.post("/chat", json={}, headers={"Origin": ALLOWED_ORIGIN}) for _ in range(11)
    ]
    assert responses[9].status_code == 422
    assert responses[10].status_code == 429
    assert responses[10].headers["access-control-allow-origin"] == ALLOWED_ORIGIN
