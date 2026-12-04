"""Tests that the report shows counts correctly and says which parts were not run."""

import datetime

from app.schemas.chat import ChatAnswer
from eval.chat_eval import AskedQuestion, ChatResults
from eval.measurement import Measurement
from eval.questions import Question
from eval.report import EvalRun, render_report
from eval.retrieval_eval import GATED, HYBRID, KEYWORD, VECTOR, RetrievalResults, SearchedQuestion

PAGE = "https://example.com/answer"
OTHER_PAGE = "https://example.com/other"


def _searched(question: str, hybrid_urls: list[str], sources: tuple[str, ...]) -> SearchedQuestion:
    return SearchedQuestion(
        question=Question(question=question, language="en", letter="fake", sources=sources),
        urls={VECTOR: [PAGE], KEYWORD: [], HYBRID: hybrid_urls, GATED: hybrid_urls},
        seconds=0.5,
    )


def _run(chat: ChatResults | None) -> EvalRun:
    return EvalRun(
        date=datetime.date(2027, 1, 2),
        settings={"LLM": "fake-model"},
        reading_seconds=[1.0, 2.0],
        retrieval=RetrievalResults(
            guidance=[
                _searched("Found question?", [PAGE], (PAGE,)),
                _searched("Missed question?", [OTHER_PAGE], (PAGE,)),
            ],
            refuse=[_searched("Unanswerable question?", [], ())],
        ),
        letters=None,
        chat=chat,
    )


def _asked(question: str, *, refused: bool) -> AskedQuestion:
    answer = ChatAnswer(
        answer="Text.",
        citations=[],
        refused=refused,
        refusal_reason="not_in_sources" if refused else None,
        redactions=[],
    )
    return AskedQuestion(
        question=Question(question=question, language="en", letter="fake"),
        answer=answer,
        judgement=None,
        request=Measurement(seconds=1.0),
    )


def test_report_without_the_llm_says_what_was_not_run() -> None:
    report = render_report(_run(chat=None))
    assert "# Evaluation report, 2027-01-02" in report
    assert report.count("**Not run.**") == 2
    assert "| Vector only | 1.00 | 1.00 |" in report
    assert "| Hybrid | 0.50 | 0.50 |" in report
    assert "- Missed question? (expected page: not found)" in report
    assert "- Found question?" not in report


def test_chat_section_lists_wrong_outcomes() -> None:
    chat = ChatResults(
        guidance=[_asked("Guidance question?", refused=True)],
        letter=[_asked("Letter question?", refused=False)],
        refuse=[_asked("Off-topic one?", refused=True), _asked("Off-topic two?", refused=False)],
    )
    report = render_report(_run(chat))
    assert "| Correct refusals | 1 of 2 (50%) |" in report
    assert "| Wrong refusals | 1 of 2 (50%) |" in report
    assert "- Not refused: Off-topic two?" in report
    assert "- Not answered: Guidance question?" in report
    assert "Off-topic one?" not in report
