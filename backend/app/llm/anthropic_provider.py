"""Anthropic implementation of the provider interface. The model ID comes from LLM_MODEL.

It uses the Messages API's structured outputs: the request carries the Pydantic model's
JSON schema in `output_config.format`, and the model's answer is constrained to that
schema. The schema is prepared with the SDK's own `transform_schema`, which drops what
the API does not support (such as number ranges) into the field descriptions; Pydantic
then checks those rules in LlmProvider.complete_structured.

`messages.parse()` is not used: it validates inside the SDK and raises without returning
the answer, and the retry in LlmProvider needs the answer to show it back to the model.

Checked against the installed SDK, anthropic 2.12.0.
"""

import logging
import time

import anthropic
from anthropic.types import AssistantMessageParam, Message, MessageParam, UserMessageParam
from pydantic import BaseModel

from app.config import Settings
from app.llm.errors import InvalidLlmOutputError, LlmRefusedError, LlmUnavailableError
from app.llm.provider import LlmProvider, Turn
from app.request_context import add_llm_usage
from app.timing import elapsed_ms

logger = logging.getLogger(__name__)

# The provider serves both letter analysis and the chat, so its messages name neither.
_UNAVAILABLE_MESSAGE = "The AI service is not available right now. Try again later."


class AnthropicProvider(LlmProvider):
    """Calls the Anthropic Messages API."""

    def __init__(self, client: anthropic.Anthropic, model: str, max_output_tokens: int) -> None:
        """Use an existing client. Tests pass one whose HTTP transport is faked."""
        self._client = client
        self._model = model
        self._max_output_tokens = max_output_tokens

    @classmethod
    def from_settings(cls, settings: Settings) -> "AnthropicProvider":
        """The production provider, configured only from Settings."""
        client = anthropic.Anthropic(
            api_key=settings.anthropic_api_key.get_secret_value(),
            timeout=settings.llm_timeout_seconds,
            # The SDK can record OpenTelemetry spans, and an environment variable can make
            # them include request content (the letter). This app does not use
            # OpenTelemetry, so tracing is switched off rather than left to the environment.
            open_telemetry=False,
        )
        return cls(
            client, model=settings.llm_model, max_output_tokens=settings.llm_max_output_tokens
        )

    def _generate_json(self, system: str, conversation: list[Turn], schema: type[BaseModel]) -> str:
        """Send one Messages API request constrained to `schema`; return the JSON text."""
        started = time.perf_counter()
        response = self._send(system, conversation, schema)
        _log_usage(response, latency_ms=elapsed_ms(started))
        add_llm_usage(response.usage.input_tokens, response.usage.output_tokens)
        return _answer_text(response)

    def _send(self, system: str, conversation: list[Turn], schema: type[BaseModel]) -> Message:
        """The API call, with every SDK error turned into an LlmError.

        The SDK has already retried connection errors, 408, 409, 429 and 5xx responses
        (twice, by default) before any of these reach us.
        """
        messages = [_message_param(turn) for turn in conversation]
        try:
            return self._client.messages.create(
                model=self._model,
                max_tokens=self._max_output_tokens,
                system=system,
                messages=messages,
                output_config={
                    "format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)}
                },
            )
        except anthropic.APIConnectionError as error:
            # Includes timeouts (APITimeoutError is a subclass).
            logger.error(
                "LLM request failed to connect", extra={"error_type": type(error).__name__}
            )
            raise LlmUnavailableError(_UNAVAILABLE_MESSAGE) from error
        except anthropic.RateLimitError as error:
            _log_status_error(error)
            raise LlmUnavailableError(
                "The AI service is busy. Wait a minute and try again."
            ) from error
        except anthropic.APIStatusError as error:
            # Authentication, unknown model, bad request, server errors. Most of these are
            # configuration problems the user cannot fix, so they share one message; the
            # log line has the details.
            _log_status_error(error)
            raise LlmUnavailableError(_UNAVAILABLE_MESSAGE) from error


def _message_param(turn: Turn) -> MessageParam:
    """One conversation turn in the SDK's request format."""
    if turn.role == "assistant":
        return AssistantMessageParam(role="assistant", content=turn.text)
    return UserMessageParam(role="user", content=turn.text)


def _answer_text(response: Message) -> str:
    """The JSON text of a finished answer, or an LlmError if the answer did not finish."""
    if response.stop_reason == "refusal":
        raise LlmRefusedError("The AI service declined to answer this request.")
    if response.stop_reason != "end_turn":
        # "max_tokens" or "model_context_window_exceeded": the JSON is cut off. No tools
        # or stop sequences are sent, so other stop reasons are not expected either.
        logger.error("LLM answer stopped early", extra={"stop_reason": response.stop_reason})
        raise InvalidLlmOutputError(
            "The AI service stopped before finishing its answer. Try again."
        )

    # With structured outputs the JSON is in the text block(s); thinking blocks, which
    # some models return first, are skipped.
    text = "".join(block.text for block in response.content if block.type == "text")
    if not text.strip():
        raise InvalidLlmOutputError("The AI service returned an empty answer. Try again.")
    return text


def _log_usage(response: Message, latency_ms: int) -> None:
    """Log what the call cost and how long it took. Metadata only, never content."""
    logger.info(
        "LLM call finished",
        extra={
            "llm_model": response.model,
            "llm_request_id": response._request_id,
            "stop_reason": response.stop_reason,
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
            "latency_ms": latency_ms,
        },
    )


def _log_status_error(error: anthropic.APIStatusError) -> None:
    """Log an API error response. Its message describes the request, not the letter."""
    logger.error(
        "LLM request was rejected",
        extra={
            "status_code": error.status_code,
            "llm_request_id": error.request_id,
            "api_error_type": error.type,
            "api_error_code": error.error_code,
            "api_message": error.api_message,
        },
    )
