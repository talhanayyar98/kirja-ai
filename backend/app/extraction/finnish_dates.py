"""Finds dates written the Finnish way ('15.3.2027', '15.03.2027') in a piece of text.

Why parse dates ourselves when the LLM already returns one: a deadline is the thing a user
most needs to be right, and the model can misread or mistype it. The date that counts is
the one written in the letter. grounding.py reads it from the letter text with this module
and uses the LLM's date only to choose between several dates in the same sentence.

Each date is also marked when a deadline word ("viimeistään", "eräpäivä", "mennessä",
...) stands next to it, which helps pick the deadline when a sentence holds two dates.

Not recognised (a deadline written this way ends up under "couldn't confirm", which is
the safe direction): month names ("15. maaliskuuta 2027"), two-digit years ("15.3.27"),
dates without a year ("15.3."), ISO dates ("2027-03-15").
"""

import datetime
import re
from dataclasses import dataclass

# d.m.yyyy with one- or two-digit day and month. OCR sometimes inserts a space after a
# dot ("15. 3. 2027"), so one space is allowed there. The lookarounds stop a match from
# starting or ending in the middle of a longer number.
_NUMERIC_DATE = re.compile(r"(?<![\d.])(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4})(?!\d)")

# Finnish words that inflect ("eräpäivä", "eräpäivänä", "eräpäivään"), matched by their
# beginning.
_DEADLINE_STEMS = ("viimeist", "eräpäiv", "määräpäiv", "määräai")
# Words matched whole: they do not inflect, or are short enough that a prefix match would
# catch unrelated words (Swedish "bygga" starts with "by").
_DEADLINE_WORDS = frozenset(
    {
        "mennessä",
        "ennen",
        "senast",
        "förfallodag",
        "förfallodagen",
        "by",
        "before",
        "due",
        "deadline",
    }
)

# How far from the date a deadline word may stand, in words. "Eräpäivä on 15.6.2027" and
# "viimeistään 15.3.2027" have it before the date; "15.3.2027 mennessä" after.
_WORDS_BEFORE = 3
_WORDS_AFTER = 1


@dataclass(frozen=True)
class FoundDate:
    """A date found in text, with its position."""

    value: datetime.date
    start: int
    end: int
    # True when a deadline word is within a few words of the date.
    near_deadline_word: bool


def find_dates(text: str) -> list[FoundDate]:
    """Every valid d.m.yyyy date in `text`, in order. Impossible dates (31.2.) are skipped."""
    found: list[FoundDate] = []
    for match in _NUMERIC_DATE.finditer(text):
        value = _to_date(day=match[1], month=match[2], year=match[3])
        if value is None:
            continue
        found.append(
            FoundDate(
                value=value,
                start=match.start(),
                end=match.end(),
                near_deadline_word=_has_deadline_word_near(text, match.start(), match.end()),
            )
        )
    return found


def _to_date(day: str, month: str, year: str) -> datetime.date | None:
    """The calendar date, or None if it does not exist (for example 30.2.2027)."""
    try:
        return datetime.date(int(year), int(month), int(day))
    except ValueError:
        return None


def _has_deadline_word_near(text: str, start: int, end: int) -> bool:
    """Whether a deadline word is among the few words before or after text[start:end]."""
    words_before = text[:start].split()[-_WORDS_BEFORE:]
    words_after = text[end:].split()[:_WORDS_AFTER]
    return any(_is_deadline_word(word) for word in [*words_before, *words_after])


def _is_deadline_word(word: str) -> bool:
    """Whether `word`, ignoring case and surrounding punctuation, signals a deadline."""
    cleaned = word.strip(".,:;()\"'").casefold()
    return cleaned in _DEADLINE_WORDS or cleaned.startswith(_DEADLINE_STEMS)
