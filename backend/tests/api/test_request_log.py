"""Tests for the log line of each request: its ID, tokens and estimated cost."""

import json
import logging
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.request_log import RequestLogMiddleware
from app.logging_setup import configure_logging
from app.request_context import add_llm_usage, current_request


def _client() -> TestClient:
    """A tiny app whose route uses the LLM twice, or fails."""
    app = FastAPI()
    app.add_middleware(RequestLogMiddleware, input_price_usd=4.0, output_price_usd=20.0)

    # A plain `def` runs in a worker thread, as the real endpoints do.
    @app.post("/chat")
    def chat() -> str:
        add_llm_usage(input_tokens=1000, output_tokens=100)
        logging.getLogger("app.somewhere").info("In the middle")
        add_llm_usage(input_tokens=500, output_tokens=50)
        return "answer"

    @app.post("/broken")
    def broken() -> str:
        raise RuntimeError("boom")

    return TestClient(app, raise_server_exceptions=False)


def _log_lines(capsys: pytest.CaptureFixture[str]) -> dict[str, dict[str, Any]]:
    """Every JSON log line, by its message."""
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    return {line["message"]: line for line in lines}


def test_a_request_is_logged_with_tokens_and_cost(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")
    response = _client().post("/chat")

    lines = _log_lines(capsys)
    finished = lines["Request finished"]
    assert finished["method"] == "POST"
    assert finished["path"] == "/chat"
    assert finished["status_code"] == 200
    assert finished["latency_ms"] >= 0
    assert finished["llm_calls"] == 2
    assert finished["input_tokens"] == 1500
    assert finished["output_tokens"] == 150
    # 1500 x 4 USD and 150 x 20 USD per million tokens.
    assert finished["estimated_cost_usd"] == 0.009
    # The same ID is on every line of the request, and in the response.
    request_id = response.headers["X-Request-ID"]
    assert finished["request_id"] == lines["In the middle"]["request_id"] == request_id


def test_a_failed_request_is_logged_as_500(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")
    assert _client().post("/broken").status_code == 500
    assert _log_lines(capsys)["Request finished"]["status_code"] == 500


def test_the_client_address_is_not_logged(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")
    _client().post("/chat")
    assert "testclient" not in capsys.readouterr().out
    # uvicorn writes access lines, with the address, only if this logger has a handler.
    assert not logging.getLogger("uvicorn.access").hasHandlers()


def test_usage_outside_a_request_is_ignored() -> None:
    add_llm_usage(input_tokens=1, output_tokens=1)
    assert current_request.get() is None
