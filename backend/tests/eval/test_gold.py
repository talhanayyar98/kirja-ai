"""Tests that the gold data matches the fictional letters it describes.

A gold quote that is not in its letter could never be matched, which would look like a
mistake of the model. The letters are redacted with a fake name detector, so the quotes are
checked against the same placeholders that the evaluation sees.
"""

import pytest

from app.extraction.finnish_dates import find_dates
from app.extraction.finnish_numbers import find_numbers
from app.extraction.grounding import normalise_whitespace
from eval.gold import letter_names, load_expected
from tests.redaction_helpers import load_gold_letter, redactor_for_names


def _redacted(letter_name: str) -> str:
    letter = load_gold_letter(letter_name)
    [text] = redactor_for_names(letter.pii.get("NAME", [])).redact_pages([letter.text]).pages
    return normalise_whitespace(text)


def test_there_are_at_least_fifteen_letters() -> None:
    assert len(letter_names()) >= 15


@pytest.mark.parametrize("letter_name", letter_names())
def test_every_letter_says_it_is_fictional(letter_name: str) -> None:
    assert load_gold_letter(letter_name).text.startswith("KUVITTEELLINEN TESTIKIRJE")


@pytest.mark.parametrize("letter_name", letter_names())
def test_deadline_quotes_are_in_the_letter_and_contain_the_date(letter_name: str) -> None:
    letter = _redacted(letter_name)
    for deadline in load_expected(letter_name).deadlines:
        assert deadline.quote in letter
        assert deadline.date in {found.value for found in find_dates(deadline.quote)}


@pytest.mark.parametrize("letter_name", letter_names())
def test_action_quotes_are_in_the_letter(letter_name: str) -> None:
    letter = _redacted(letter_name)
    for action in load_expected(letter_name).actions:
        assert action.quotes
        for quote in action.quotes:
            assert quote in letter


@pytest.mark.parametrize("letter_name", letter_names())
def test_amounts_and_reference_numbers_are_in_the_letter(letter_name: str) -> None:
    letter = _redacted(letter_name)
    expected = load_expected(letter_name)
    numbers = set(find_numbers(letter))
    assert {amount.value for amount in expected.amounts} <= numbers
    for reference in expected.reference_numbers:
        assert reference.number in letter
