"""Tests for the Anthropic provider, using the real SDK with a fake HTTP transport.

No request leaves the process: httpx2's MockTransport answers in place of the API. The
SDK code that builds the request and parses the response runs unchanged, so these tests
check our use of the SDK, not a mock of it.
"""

import json
import logging
from collections.abc import Callable
from typing import Any

import anthropic
import httpx2
import pytest

from app.config import Settings
from app.llm.anthropic_provider import AnthropicProvider
from app.llm.errors import InvalidLlmOutputError, LlmRefusedError, LlmUnavailableError
from app.llm.provider import Prompt
from app.logging_setup import configure_logging
from app.schemas.extraction import LetterExtraction
from eval.measurement import LLM_CALL_MESSAGE
from tests.constants import FAKE_ANTHROPIC_API_KEY, FAKE_LLM_MODEL
from tests.llm_fakes import extraction_json

Handler = Callable[[httpx2.Request], httpx2.Response]

# Appears only in the letter that is sent, so a test can tell if letter text was logged.
LETTER_MARKER = "Kuvitteellinen-kirje-7f3a"
PROMPT = Prompt(system="System instructions.", user=f"<letter>{LETTER_MARKER}</letter>")


def _message(
    text: str, stop_reason: str = "end_turn", with_thinking: bool = False
) -> dict[str, Any]:
    """A Messages API response body."""
    content: list[dict[str, Any]] = [{"type": "text", "text": text}]
    if with_thinking:
        content.insert(0, {"type": "thinking", "thinking": "", "signature": "fake-signature"})
    return {
        "id": "msg_fake",
        "type": "message",
        "role": "assistant",
        "model": FAKE_LLM_MODEL,
        "content": content,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 120, "output_tokens": 45},
    }


def _provider(handler: Handler) -> AnthropicProvider:
    client = anthropic.Anthropic(
        api_key=FAKE_ANTHROPIC_API_KEY,
        base_url="http://anthropic.test",
        max_retries=0,
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)),
    )
    return AnthropicProvider(client, model=FAKE_LLM_MODEL, max_output_tokens=4000)


def _answering(body: dict[str, Any], status_code: int = 200) -> Handler:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(status_code, json=body, headers={"request-id": "req_fake"})

    return handler


def test_request_uses_the_configured_model_and_a_json_schema() -> None:
    sent: list[dict[str, Any]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return httpx2.Response(200, json=_message(extraction_json()))

    _provider(handler).complete_structured(PROMPT, LetterExtraction)

    [body] = sent
    assert body["model"] == FAKE_LLM_MODEL
    assert body["max_tokens"] == 4000
    assert body["system"] == "System instructions."
    assert body["messages"] == [{"role": "user", "content": PROMPT.user}]
    output_format = body["output_config"]["format"]
    assert output_format["type"] == "json_schema"
    schema = output_format["schema"]
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(LetterExtraction.model_fields)


def test_answer_after_a_thinking_block_is_parsed() -> None:
    answer = extraction_json(summary="Parsed.")
    provider = _provider(_answering(_message(answer, with_thinking=True)))

    result = provider.complete_structured(PROMPT, LetterExtraction)

    assert result.summary == "Parsed."


def test_retry_sends_the_previous_answer_back() -> None:
    sent: list[dict[str, Any]] = []
    answers = [extraction_json(summary=None), extraction_json(summary="Fixed.")]

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return httpx2.Response(200, json=_message(answers[len(sent) - 1]))

    result = _provider(handler).complete_structured(PROMPT, LetterExtraction)

    assert result.summary == "Fixed."
    assert [m["role"] for m in sent[1]["messages"]] == ["user", "assistant", "user"]
    assert sent[1]["messages"][1]["content"] == answers[0]


def test_refusal_is_an_error() -> None:
    provider = _provider(_answering(_message("", stop_reason="refusal")))

    with pytest.raises(LlmRefusedError):
        provider.complete_structured(PROMPT, LetterExtraction)


def test_answer_cut_off_by_the_token_limit_is_an_error() -> None:
    provider = _provider(_answering(_message('{"summary": "cut', stop_reason="max_tokens")))

    with pytest.raises(InvalidLlmOutputError, match="stopped before finishing"):
        provider.complete_structured(PROMPT, LetterExtraction)


def test_empty_answer_is_an_error() -> None:
    provider = _provider(_answering(_message("  ")))

    with pytest.raises(InvalidLlmOutputError, match="empty"):
        provider.complete_structured(PROMPT, LetterExtraction)


@pytest.mark.parametrize(
    ("status_code", "message"),
    [(429, "busy"), (500, "right now"), (401, "right now"), (404, "right now")],
)
def test_api_errors_become_unavailable_errors(status_code: int, message: str) -> None:
    error_body = {"type": "error", "error": {"type": "api_error", "message": "Fake error."}}
    provider = _provider(_answering(error_body, status_code=status_code))

    with pytest.raises(LlmUnavailableError, match=message):
        provider.complete_structured(PROMPT, LetterExtraction)


def test_connection_failure_becomes_an_unavailable_error() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused", request=request)

    with pytest.raises(LlmUnavailableError):
        _provider(handler).complete_structured(PROMPT, LetterExtraction)


def test_usage_is_logged_without_content(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    provider = _provider(_answering(_message(extraction_json(summary="Secret summary."))))

    provider.complete_structured(PROMPT, LetterExtraction)

    [record] = [r for r in caplog.records if r.getMessage() == LLM_CALL_MESSAGE]
    assert vars(record)["input_tokens"] == 120
    assert vars(record)["output_tokens"] == 45
    assert vars(record)["llm_model"] == FAKE_LLM_MODEL
    logged = json.dumps([vars(r) for r in caplog.records], default=str)
    assert LETTER_MARKER not in logged
    assert "Secret summary." not in logged


def test_debug_logging_does_not_leak_the_letter(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("DEBUG")
    provider = _provider(_answering(_message(extraction_json())))

    provider.complete_structured(PROMPT, LetterExtraction)

    output = capsys.readouterr().out
    assert "LLM call finished" in output
    assert LETTER_MARKER not in output


def test_the_sdk_does_log_request_bodies_at_debug(capsys: pytest.CaptureFixture[str]) -> None:
    # Why the SDK's logger is pinned at INFO: without the pin, DEBUG logging writes the
    # letter into the logs. This proves the test above would catch a regression.
    configure_logging("DEBUG")
    logging.getLogger("anthropic").setLevel(logging.DEBUG)
    try:
        _provider(_answering(_message(extraction_json()))).complete_structured(
            PROMPT, LetterExtraction
        )
    finally:
        configure_logging("INFO")

    assert LETTER_MARKER in capsys.readouterr().out


def test_production_provider_is_built_from_settings(test_environment: None) -> None:
    settings = Settings(_env_file=None)

    provider = AnthropicProvider.from_settings(settings)

    assert provider._model == FAKE_LLM_MODEL
    assert provider._client.api_key == FAKE_ANTHROPIC_API_KEY
    assert provider._client.timeout == settings.llm_timeout_seconds
