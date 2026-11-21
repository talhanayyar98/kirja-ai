"""Tests for finding Finnish-style dates and the deadline words next to them."""

import datetime

import pytest

from app.extraction.finnish_dates import find_dates


def _values(text: str) -> list[datetime.date]:
    return [found.value for found in find_dates(text)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("15.3.2027", datetime.date(2027, 3, 15)),
        ("05.03.2027", datetime.date(2027, 3, 5)),
        ("1.12.2027", datetime.date(2027, 12, 1)),
        # OCR sometimes puts a space after the dots.
        ("15. 3. 2027", datetime.date(2027, 3, 15)),
        # Sentence punctuation around the date.
        ("viimeistään 15.3.2027.", datetime.date(2027, 3, 15)),
        ("(15.3.2027)", datetime.date(2027, 3, 15)),
        ("29.2.2028", datetime.date(2028, 2, 29)),
    ],
)
def test_finds_numeric_dates(text: str, expected: datetime.date) -> None:
    assert _values(text) == [expected]


@pytest.mark.parametrize(
    "text",
    [
        "31.2.2027",  # no 31 February
        "29.2.2027",  # 2027 is not a leap year
        "15.13.2027",  # no month 13
        "0.3.2027",  # no day 0
        "15.3.27",  # two-digit year: not supported
        "15.3.",  # no year
        "2027-03-15",  # ISO: not a Finnish format
        "15. maaliskuuta 2027",  # month names: not supported
    ],
)
def test_ignores_impossible_and_unsupported_dates(text: str) -> None:
    assert _values(text) == []


@pytest.mark.parametrize("text", ["115.3.2027", "15.3.20271", "1.15.3.2027"])
def test_does_not_match_inside_a_longer_number(text: str) -> None:
    assert _values(text) == []


def test_finds_every_date_in_order_with_positions() -> None:
    text = "Päiväys 3.2.2027. Maksa viimeistään 15.3.2027."

    found = find_dates(text)

    assert [date.value for date in found] == [datetime.date(2027, 2, 3), datetime.date(2027, 3, 15)]
    assert text[found[1].start : found[1].end] == "15.3.2027"


@pytest.mark.parametrize(
    "text",
    [
        "Maksa summa viimeistään 15.3.2027.",
        "Eräpäivä on 15.6.2027.",
        "Eräpäivä: 15.6.2027",
        "Maksun eräpäivänä 15.6.2027 tili veloitetaan.",  # inflected form
        "Palauta lomake 15.3.2027 mennessä.",  # the word comes after the date
        "Määräpäivä 15.3.2027",
        "Send the documents before 28.4.2027.",
        "Pay by 15.3.2027.",
        "Betala senast 15.3.2027.",
    ],
)
def test_marks_dates_next_to_a_deadline_word(text: str) -> None:
    [found] = find_dates(text)

    assert found.near_deadline_word


@pytest.mark.parametrize(
    "text",
    [
        "Päiväys 3.2.2027",
        "Päätös on tehty 3.2.2027.",
        # "by" must be a whole word: Swedish "byggnaden" (the building) is not a deadline.
        "Byggnaden 15.3.2027 renoveras.",
        # A deadline word more than three words before the date does not count.
        "viimeistään yksi kaksi kolme neljä 15.3.2027",
    ],
)
def test_does_not_mark_dates_without_a_deadline_word(text: str) -> None:
    [found] = find_dates(text)

    assert not found.near_deadline_word
