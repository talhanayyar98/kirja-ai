"""Verifies the LLM's extraction against the letter and builds the LetterAnalysis from what holds.

The rule: the LLM's quote is only used to *find* the place in the letter that an item
comes from. Everything the user is shown as a fact is then read from the letter itself:

1. Each source_quote is looked up in the redacted letter text, ignoring differences in
   whitespace. If it is not there exactly, the most similar passage is accepted when its
   rapidfuzz similarity reaches `min_similarity` (ADR-019). The quote the user sees is
   that passage of the letter, not the LLM's copy of it.
2. A deadline's date is read from that passage (finnish_dates.py). If the LLM's date
   disagrees, the letter's date is used and the mismatch is logged.
3. An amount's number must be written in that passage (finnish_numbers.py).

Why the values must come from the letter: the fuzzy match that tolerates an LLM quietly
fixing an OCR error ("viimeistaan" -> "viimeistään") also tolerates a changed digit. The
quote "Maksa summa viimeistään 16.3.2027." scores about 97 out of 100 against a letter
that says 15.3.2027. Reading the date from the letter makes that harmless.

Items that fail a check are not shown as facts: they become entries in `uncertainties`.
"""

import datetime
import logging
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from rapidfuzz import fuzz

from app.extraction.finnish_dates import find_dates
from app.extraction.finnish_numbers import find_numbers
from app.schemas.extraction import (
    ExtractedAction,
    ExtractedAmount,
    ExtractedDeadline,
    LetterExtraction,
)
from app.schemas.letter import Amount, Deadline, LetterAnalysis, RequiredAction, SourceQuote

logger = logging.getLogger(__name__)

# A whole group of digits directly before or after a number, separated by one space.
# "Whole" means it is not part of a date or decimal ("15.3.2027", "412,50"), so a
# reference number is never glued to a neighbouring date or amount.
_DIGIT_GROUP_BEFORE = re.compile(r"(?<!\S)\d+ $")
_DIGIT_GROUP_AFTER = re.compile(r" \d+\b(?![.,]\d)")
# Sentence punctuation that whole-word widening can attach to a reference number.
_EDGE_PUNCTUATION = ".,:;"


@dataclass(frozen=True)
class Unverified:
    """An extracted item that could not be confirmed, and why, for `uncertainties`."""

    message: str


def ground_extraction(
    extraction: LetterExtraction, letter_text: str, min_similarity: float
) -> LetterAnalysis:
    """Check every item of `extraction` against `letter_text`; keep only what holds."""
    letter = normalise_whitespace(letter_text)
    deadline_results = [
        _ground_deadline(item, letter, min_similarity) for item in extraction.deadlines
    ]
    amount_results = [_ground_amount(item, letter, min_similarity) for item in extraction.amounts]
    reference_results = [
        _ground_reference(item, letter, min_similarity) for item in extraction.reference_numbers
    ]

    deadlines = [result for result in deadline_results if isinstance(result, Deadline)]
    new_deadline_index = _new_deadline_indexes(deadline_results)
    action_results = [
        _ground_action(item, letter, min_similarity, new_deadline_index)
        for item in extraction.required_actions
    ]

    every_result = [*deadline_results, *amount_results, *reference_results, *action_results]
    unverified = [result.message for result in every_result if isinstance(result, Unverified)]
    _log_outcome(deadline_results, amount_results, reference_results, action_results)

    return LetterAnalysis(
        sender=extraction.sender,
        letter_type=extraction.letter_type,
        summary=extraction.summary,
        deadlines=deadlines,
        amounts=[result for result in amount_results if isinstance(result, Amount)],
        reference_numbers=[
            result for result in reference_results if isinstance(result, SourceQuote)
        ],
        required_actions=[
            result for result in action_results if isinstance(result, RequiredAction)
        ],
        uncertainties=[*extraction.uncertainties, *unverified],
    )


# --- Finding a quote in the letter ---------------------------------------------------


def normalise_whitespace(text: str) -> str:
    """Collapse every run of whitespace (including line breaks) to one space.

    OCR and the LLM disagree about line breaks and spacing far more often than about
    words, and the difference never changes the meaning.
    """
    return " ".join(text.split())


def find_in_letter(quote: str, letter: str, min_similarity: float) -> tuple[int, int] | None:
    """Where in `letter` the passage that `quote` was copied from is, or None.

    `letter` must already be whitespace-normalised. Returns (start, end) such that
    letter[start:end] is the passage, widened to whole words. An exact match is tried
    first. Then rapidfuzz's partial_ratio finds the passage of the letter most similar to
    the quote (a score from 0 to 100), which is accepted at `min_similarity` or above.
    """
    needle = normalise_whitespace(quote)
    if not needle or len(needle) > len(letter):
        return None

    start = letter.find(needle)
    if start >= 0:
        end = start + len(needle)
    else:
        alignment = fuzz.partial_ratio_alignment(needle, letter, score_cutoff=min_similarity)
        if alignment is None:
            return None
        start, end = alignment.dest_start, alignment.dest_end
    return _widen_to_whole_words(letter, start, end)


def _widen_to_whole_words(text: str, start: int, end: int) -> tuple[int, int]:
    """Extend text[start:end] to word boundaries.

    A quote that stops inside a word must not be shown, or parsed, as if it were whole:
    "412,5" inside "412,50" has to become "412,50". The similarity search can also cut a
    word in half, because it returns a window the length of the quote.
    """
    while start > 0 and text[start - 1] != " ":
        start -= 1
    while end < len(text) and text[end] != " ":
        end += 1
    return start, end


def _passage(quote: str, letter: str, min_similarity: float) -> str | None:
    """The text of the passage that `quote` was copied from, or None."""
    span = find_in_letter(quote, letter, min_similarity)
    if span is None:
        return None
    start, end = span
    return letter[start:end]


# --- Checking each kind of item -------------------------------------------------------


def _ground_deadline(
    item: ExtractedDeadline, letter: str, min_similarity: float
) -> Deadline | Unverified:
    """A deadline whose quote is in the letter, dated by the letter's own text."""
    passage = _passage(item.source_quote, letter, min_similarity)
    if passage is None:
        return Unverified(_not_found_message("deadline", item.description, item.source_quote))

    letter_date = _deadline_date_in(passage, claimed=item.date)
    if letter_date is None:
        return Unverified(
            f'Could not confirm the deadline "{item.description}" ({item.date.isoformat()}): '
            f'no single clear date was found in the letter text "{passage}".'
        )
    if letter_date != item.date:
        # Days only, never the dates: a misread date could be a date of birth, which the
        # redactor does not hide on its own.
        logger.warning(
            "LLM deadline date differs from the letter; using the letter's date",
            extra={"difference_days": (item.date - letter_date).days},
        )
    return Deadline(
        date=letter_date,
        description=item.description,
        source=SourceQuote(text=passage, verified=True),
    )


def _deadline_date_in(passage: str, claimed: datetime.date) -> datetime.date | None:
    """The deadline date written in `passage`, or None if it cannot be told.

    - The LLM's date, if the passage contains it.
    - Otherwise the passage's only date, or its only date next to a deadline word.
    - Otherwise (no date, or several equally likely) None.
    """
    found = find_dates(passage)
    all_dates = {date.value for date in found}
    if claimed in all_dates:
        return claimed
    if len(all_dates) == 1:
        return next(iter(all_dates))
    near_deadline_word = {date.value for date in found if date.near_deadline_word}
    if len(near_deadline_word) == 1:
        return next(iter(near_deadline_word))
    return None


def _ground_amount(
    item: ExtractedAmount, letter: str, min_similarity: float
) -> Amount | Unverified:
    """An amount whose quote is in the letter and contains the amount's number."""
    passage = _passage(item.source_quote, letter, min_similarity)
    if passage is None:
        return Unverified(_not_found_message("amount", item.description, item.source_quote))

    letter_value = _matching_number(passage, item.value)
    if letter_value is None:
        return Unverified(
            f'Could not confirm the amount "{item.description}" ({item.value} {item.currency}): '
            f'the number is not in the letter text "{passage}".'
        )
    return Amount(
        value=letter_value,
        currency=item.currency,
        description=item.description,
        source=SourceQuote(text=passage, verified=True),
    )


def _matching_number(passage: str, value: Decimal) -> Decimal | None:
    """The number in `passage` equal to `value`, as the letter writes it, or None.

    Decimal equality ignores trailing zeros, so the LLM's 412.5 matches the letter's
    "412,50", and the letter's Decimal("412.50") is what is returned.
    """
    for number in find_numbers(passage):
        if number == value:
            return number
    return None


def _ground_reference(
    reference: str, letter: str, min_similarity: float
) -> SourceQuote | Unverified:
    """A reference number that is written in the letter, as the letter writes it, in full."""
    span = find_in_letter(reference, letter, min_similarity)
    if span is None:
        return Unverified(f'Could not confirm the reference number "{reference}" in the letter.')
    start, end = _extend_over_digit_groups(letter, *span)
    return SourceQuote(text=letter[start:end].strip(_EDGE_PUNCTUATION), verified=True)


def _extend_over_digit_groups(text: str, start: int, end: int) -> tuple[int, int]:
    """Extend a number to the space-separated digit groups right before and after it.

    If the LLM drops the last group of "1234 5678 9012 3", what is left is still an exact
    match, and the user would be shown a reference number that is one digit short.
    """
    while text[start].isdigit() and (before := _DIGIT_GROUP_BEFORE.search(text, 0, start)):
        start = before.start()
    while text[end - 1].isdigit() and (after := _DIGIT_GROUP_AFTER.match(text, end)):
        end = after.end()
    return start, end


def _ground_action(
    item: ExtractedAction,
    letter: str,
    min_similarity: float,
    new_deadline_index: dict[int, int],
) -> RequiredAction | Unverified:
    """An action whose quote is in the letter.

    Its deadline link is renumbered, because unverified deadlines were removed from the
    list. A link to a removed deadline becomes None: that deadline is in `uncertainties`.
    """
    passage = _passage(item.source_quote, letter, min_similarity)
    if passage is None:
        return Unverified(_not_found_message("action", item.action, item.source_quote))

    deadline_ref = None
    if item.deadline_index is not None:
        deadline_ref = new_deadline_index.get(item.deadline_index)
    return RequiredAction(
        action=item.action,
        deadline_ref=deadline_ref,
        source=SourceQuote(text=passage, verified=True),
    )


def _new_deadline_indexes(results: list[Deadline | Unverified]) -> dict[int, int]:
    """Map each verified deadline's position in the LLM's list to its position in ours."""
    verified_positions = [
        position for position, result in enumerate(results) if isinstance(result, Deadline)
    ]
    return {old: new for new, old in enumerate(verified_positions)}


def _not_found_message(kind: str, what: str, quote: str) -> str:
    """The uncertainty entry for an item whose quote is not in the letter."""
    return f'Could not confirm the {kind} "{what}": the quoted text "{quote}" is not in the letter.'


def _log_outcome(*result_lists: Sequence[object]) -> None:
    """Log how many items of each kind were verified. Counts only, never content."""
    kinds = ("deadlines", "amounts", "reference_numbers", "required_actions")
    verified: Counter[str] = Counter()
    unverified: Counter[str] = Counter()
    for kind, results in zip(kinds, result_lists, strict=True):
        for result in results:
            if isinstance(result, Unverified):
                unverified[kind] += 1
            else:
                verified[kind] += 1
    logger.info(
        "Extraction grounded",
        extra={"verified": dict(verified), "unverified": dict(unverified)},
    )
