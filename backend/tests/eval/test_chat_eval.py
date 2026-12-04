"""Tests for the chat evaluation: the real answerer and measurements, with a fake LLM and search."""

import json
import logging

import pytest

from app.config import get_settings
from app.llm.errors import InvalidLlmOutputError, LlmUnavailableError
from eval.chat_eval import AskedQuestion, ChatTools, ask
from eval.questions import Question
from tests.chat_fakes import (
    FAKE_LICENCES,
    NOT_FOUND_JSON,
    FakeSearch,
    guidance_hit,
    model_answer_json,
)
from tests.llm_fakes import FakeLlmProvider
from tests.redaction_helpers import redactor_for_names

LETTER = "Maksa viimeistään 15.3.2027."
HIT = guidance_hit(1, 0.9)
QUESTION = Question(
    question="Can I pay later?", language="en", letter="fake", sources=(HIT.chunk.url,)
)
JUDGEMENT_JSON = json.dumps(
    {
        "claims": [
            {"claim": "Pay by 15 March.", "reason": "The letter says so.", "supported": True},
            {"claim": "There is a fee.", "reason": "No source says so.", "supported": False},
        ]
    }
)


def _ask(llm: FakeLlmProvider, judge: FakeLlmProvider | None = None) -> AskedQuestion:
    tools = ChatTools(
        search=FakeSearch(hits=[HIT]),
        llm=llm,
        judge=judge or FakeLlmProvider(answers=[JUDGEMENT_JSON]),
        redactor=redactor_for_names([]),
        licences=FAKE_LICENCES,
        settings=get_settings(),
        letters={"fake": LETTER},
    )
    return ask(QUESTION, tools)


@pytest.mark.usefixtures("test_environment")
def test_an_answer_is_judged_and_its_citations_are_compared() -> None:
    judge = FakeLlmProvider(answers=[JUDGEMENT_JSON])
    asked = _ask(FakeLlmProvider(answers=[model_answer_json("Pay by 15 March [L1][1].")]), judge)
    assert asked.answered
    assert not asked.wrote_invalid_citations
    assert asked.cites_expected_page
    assert asked.cites_letter
    assert [claim.supported for claim in asked.claims] == [True, False]
    # The judge sees the letter, the cited passage and the answer.
    sent = judge.calls[0].all_text()
    assert LETTER in sent
    assert HIT.chunk.text in sent
    assert "Pay by 15 March" in sent


@pytest.mark.usefixtures("test_environment")
def test_a_refusal_is_not_judged() -> None:
    judge = FakeLlmProvider(answers=[JUDGEMENT_JSON])
    asked = _ask(FakeLlmProvider(answers=[NOT_FOUND_JSON]), judge)
    assert asked.refused
    assert not asked.claims
    assert not judge.calls


@pytest.mark.usefixtures("test_environment")
def test_a_corrected_answer_still_counts_as_invalid_citations_at_first() -> None:
    answers = [model_answer_json("Pay [9]."), model_answer_json("Pay [1].")]
    asked = _ask(FakeLlmProvider(answers=[*answers]))
    assert asked.answered
    assert asked.wrote_invalid_citations


@pytest.mark.usefixtures("test_environment")
def test_an_unusable_answer_is_a_failed_request() -> None:
    def fail() -> str:
        raise InvalidLlmOutputError("Unusable.")

    asked = _ask(FakeLlmProvider(answers=[fail]))
    assert asked.request.failed
    assert not asked.answered
    assert not asked.refused


@pytest.mark.usefixtures("test_environment")
def test_an_unreachable_llm_ends_the_run() -> None:
    def fail() -> str:
        raise LlmUnavailableError("Unavailable.")

    with pytest.raises(LlmUnavailableError):
        _ask(FakeLlmProvider(answers=[fail]))
    # Measuring must not leave its log handler behind, whatever happens.
    assert not logging.getLogger("app").handlers
