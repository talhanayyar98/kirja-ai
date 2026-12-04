"""Tests that the evaluation questions refer to letters and pages that exist.

An expected page that is not in the knowledge base could never be found, which would look
like a mistake of the search.
"""

import yaml

from app.knowledge.sources import load_sources
from eval.gold import letter_names
from eval.questions import QUESTIONS_FILE, load_questions

CALIBRATION_FILE = QUESTIONS_FILE.parent / "relevance_calibration.yaml"

QUESTIONS = load_questions()
EVERY_QUESTION = [*QUESTIONS.guidance, *QUESTIONS.letter, *QUESTIONS.refuse]


def test_there_are_at_least_thirty_questions_including_refusals() -> None:
    assert len(EVERY_QUESTION) >= 30
    assert QUESTIONS.refuse


def test_no_question_is_listed_twice() -> None:
    assert len({question.question for question in EVERY_QUESTION}) == len(EVERY_QUESTION)


def test_every_question_names_an_existing_letter() -> None:
    assert {question.letter for question in EVERY_QUESTION} <= set(letter_names())


def test_only_guidance_questions_have_expected_pages() -> None:
    assert all(question.sources for question in QUESTIONS.guidance)
    assert not any(question.sources for question in [*QUESTIONS.letter, *QUESTIONS.refuse])


def test_every_expected_page_is_in_the_knowledge_base() -> None:
    known_pages = {page.url for page in load_sources().pages}
    assert {url for question in QUESTIONS.guidance for url in question.sources} <= known_pages


def test_no_question_was_used_to_choose_the_relevance_threshold() -> None:
    calibration = yaml.safe_load(CALIBRATION_FILE.read_text(encoding="utf-8"))
    calibration_questions = {
        question
        for group in [*calibration["knowledge_base"].values(), *calibration["letters"].values()]
        for question in group
    } | set(calibration["generic_letter_questions"])
    assert not calibration_questions & {question.question for question in EVERY_QUESTION}
