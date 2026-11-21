"""Tests for LlmProvider.complete_structured: validation and the single retry."""

import json
import logging

import pytest

from app.llm.errors import InvalidLlmOutputError
from app.llm.provider import Prompt
from app.schemas.extraction import LetterExtraction
from tests.llm_fakes import FakeLlmProvider, extraction_json

PROMPT = Prompt(system="System instructions.", user="The letter.")

VALID = extraction_json(summary="A valid answer.")
# Valid JSON for the schema the provider enforces, but "euroa" breaks the currency
# pattern, which only Pydantic checks.
INVALID_CURRENCY = extraction_json(
    amounts=[
        {
            "value": 412.5,
            "currency": "euroa",
            "description": "Unpaid tax",
            "source_quote": "Maksamatta on 412,50 euroa.",
        }
    ]
)
# A link to a deadline that does not exist: a rule no JSON schema can express.
DANGLING_DEADLINE_INDEX = extraction_json(
    required_actions=[{"action": "Pay", "deadline_index": 2, "source_quote": "Maksa."}]
)


def test_valid_answer_is_returned_after_one_call() -> None:
    provider = FakeLlmProvider(answers=[VALID])

    result = provider.complete_structured(PROMPT, LetterExtraction)

    assert result.summary == "A valid answer."
    assert len(provider.calls) == 1
    [call] = provider.calls
    assert call.system == "System instructions."
    assert [(turn.role, turn.text) for turn in call.conversation] == [("user", "The letter.")]


@pytest.mark.parametrize("invalid", [INVALID_CURRENCY, DANGLING_DEADLINE_INDEX, "not json"])
def test_invalid_answer_is_retried_once(invalid: str) -> None:
    provider = FakeLlmProvider(answers=[invalid, VALID])

    result = provider.complete_structured(PROMPT, LetterExtraction)

    assert result.summary == "A valid answer."
    assert len(provider.calls) == 2


def test_retry_shows_the_model_its_answer_and_the_errors() -> None:
    provider = FakeLlmProvider(answers=[INVALID_CURRENCY, VALID])

    provider.complete_structured(PROMPT, LetterExtraction)

    retry = provider.calls[1]
    roles = [turn.role for turn in retry.conversation]
    assert roles == ["user", "assistant", "user"]
    assert retry.conversation[1].text == INVALID_CURRENCY
    correction = retry.conversation[2].text
    assert "- amounts.0.currency: String should match pattern" in correction
    assert "Answer again with the complete corrected JSON." in correction


def test_retry_message_names_the_dangling_index() -> None:
    provider = FakeLlmProvider(answers=[DANGLING_DEADLINE_INDEX, VALID])

    provider.complete_structured(PROMPT, LetterExtraction)

    correction = provider.calls[1].conversation[2].text
    assert "required_actions[0].deadline_index is 2, but there are only 0 deadlines" in correction


def test_second_invalid_answer_is_an_error() -> None:
    provider = FakeLlmProvider(answers=[INVALID_CURRENCY, INVALID_CURRENCY])

    with pytest.raises(InvalidLlmOutputError, match="unexpected format"):
        provider.complete_structured(PROMPT, LetterExtraction)
    assert len(provider.calls) == 2


def test_validation_failures_log_field_locations_but_no_values(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    provider = FakeLlmProvider(answers=[INVALID_CURRENCY, INVALID_CURRENCY])

    with pytest.raises(InvalidLlmOutputError):
        provider.complete_structured(PROMPT, LetterExtraction)

    records = [r for r in caplog.records if "failed validation" in r.getMessage()]
    assert len(records) == 2
    assert vars(records[0])["error_locations"] == ["amounts.0.currency"]
    assert vars(records[0])["error_types"] == ["string_pattern_mismatch"]
    logged = json.dumps([vars(r) for r in caplog.records], default=str)
    assert "euroa" not in logged
    assert "Maksamatta" not in logged
