"""Checks that a reply draft uses no number and no placeholder that the analysis lacks.

Why: the user may send the draft to an agency or follow it step by step. A reference
number, amount, date or phone number the model made up is the most harmful error it can
make there: a payment with a wrong reference number goes astray. Every number in the
analysis was found in the letter (ADR-019, ADR-020), so "every number in the draft is a
number of the analysis" is a rule code can check. The reply draft is regenerated once
when the check fails, and an error when it fails twice (ADR-034).

How numbers are compared: every run of digits is read as an integer, so "03" equals
"3", and Arabic-Indic digits equal Western ones. Runs rather than whole numbers, so an
amount of 1234.50 is accepted as "1 234,50", "1234,50" or "1,234.50". A reference
number is accepted with or without its spaces.

What it cannot catch: a number written in words ("kolme päivää"), the right numbers in
the wrong places (the right amount next to the wrong date), and made-up facts without
digits, such as an invented office name. Small numbers pass easily, because most
analyses contain them in dates.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass

from app.actions.analysis_texts import all_texts
from app.privacy.redactor import PLACEHOLDER_PATTERN
from app.schemas.letter import LetterAnalysis

# \d matches every Unicode decimal digit, and int() reads all of them.
_DIGIT_RUN = re.compile(r"\d+")


@dataclass(frozen=True)
class DraftCheck:
    """The result of checking one draft."""

    # As written in the draft, each once, in order of appearance.
    unknown_numbers: tuple[str, ...]
    unknown_placeholders: tuple[str, ...]

    @property
    def is_valid(self) -> bool:
        """True when every number and placeholder in the draft is in the analysis."""
        return not self.unknown_numbers and not self.unknown_placeholders

    def problems(self) -> list[str]:
        """One sentence per problem, for the model's second attempt.

        They contain numbers from the draft, so they are sent to the model (which wrote
        them) but never logged.
        """
        return [
            *(
                f"It contains the number {number}, which is not in the analysis."
                for number in self.unknown_numbers
            ),
            *(
                f"It contains the placeholder {placeholder}, which is not in the analysis."
                for placeholder in self.unknown_placeholders
            ),
        ]


def check_draft(draft_texts: Iterable[str], analysis: LetterAnalysis) -> DraftCheck:
    """Compare the numbers and placeholders of `draft_texts` with those of `analysis`."""
    texts = list(draft_texts)
    known_numbers = allowed_numbers(analysis)
    known_placeholders = _placeholders_in(all_texts(analysis))

    unknown_numbers: list[str] = []
    unknown_placeholders: list[str] = []
    for text in texts:
        for run in _digit_runs(text):
            if int(run) not in known_numbers and run not in unknown_numbers:
                unknown_numbers.append(run)
        for match in PLACEHOLDER_PATTERN.finditer(text):
            placeholder = match.group(0)
            if placeholder not in known_placeholders and placeholder not in unknown_placeholders:
                unknown_placeholders.append(placeholder)
    return DraftCheck(
        unknown_numbers=tuple(unknown_numbers), unknown_placeholders=tuple(unknown_placeholders)
    )


def allowed_numbers(analysis: LetterAnalysis) -> frozenset[int]:
    """Every number the draft may contain.

    The digit runs of every text field (quotes included), the day, month and year of
    every deadline, the whole and decimal parts of every amount, and every reference
    number with its spaces removed.
    """
    numbers: set[int] = set()
    for text in all_texts(analysis):
        numbers.update(int(run) for run in _digit_runs(text))
    for deadline in analysis.deadlines:
        numbers.update((deadline.date.day, deadline.date.month, deadline.date.year))
    for amount in analysis.amounts:
        # As read from the letter (412.50) and without trailing zeros (412.5), both of
        # which a translation may use. format(..., "f") never writes an exponent.
        for value in (amount.value, amount.value.normalize()):
            numbers.update(int(run) for run in _digit_runs(format(value, "f")))
    for reference in analysis.reference_numbers:
        digits = "".join(_digit_runs(reference.text))
        if digits:
            numbers.add(int(digits))
    return frozenset(numbers)


def _digit_runs(text: str) -> list[str]:
    """The runs of digits in `text`, outside placeholders: [NAME_1]'s 1 is not a number."""
    return _DIGIT_RUN.findall(PLACEHOLDER_PATTERN.sub(" ", text))


def _placeholders_in(texts: Iterable[str]) -> set[str]:
    """Every placeholder, such as [IBAN_1], that occurs in `texts`."""
    return {match.group(0) for text in texts for match in PLACEHOLDER_PATTERN.finditer(text)}
