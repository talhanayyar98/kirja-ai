"""Evaluates the letter analysis: the real pipeline, on every fictional letter, against gold data.

Each letter is analysed from its clean scan (PNG), so OCR and redaction are part of what is
measured, as they are for a user. Costs one LLM call per letter, or two if the first answer
fails validation.
"""

from dataclasses import dataclass, field

from app import pipeline
from app.config import Settings
from app.extraction.grounding import find_in_letter, normalise_whitespace
from app.llm.provider import LlmProvider
from app.privacy.redactor import Redactor
from app.schemas.letter import Deadline, LetterAnalysis, SourceQuote
from eval.gold import (
    LETTERS_DIR,
    ExpectedAnalysis,
    GoldAction,
    GoldDeadline,
    GoldItem,
    letter_names,
    load_expected,
)
from eval.measurement import Measurement, measure
from eval.metrics import FieldCounts, compare

GROUNDING_MESSAGE = "Extraction grounded"


@dataclass(frozen=True)
class LetterScore:
    """How the analysis of one letter compares with its gold data."""

    deadlines: FieldCounts
    amounts: FieldCounts
    reference_numbers: FieldCounts
    actions: FieldCounts
    # Of the expected deadlines that were found, how many have exactly the right date.
    exact_dates: int


@dataclass(frozen=True)
class AnalysedLetter:
    """One letter's score and what the request took."""

    name: str
    score: LetterScore
    request: Measurement = field(repr=False)

    def quote_count(self, outcome: str) -> int:
        """How many items the LLM extracted that grounding found "verified" or "unverified"."""
        return sum(sum(line[outcome].values()) for line in self.request.logged(GROUNDING_MESSAGE))


def evaluate_extraction(
    settings: Settings, redactor: Redactor, llm: LlmProvider
) -> list[AnalysedLetter]:
    """Analyse and score every letter."""
    return [_analyse(name, settings, redactor, llm) for name in letter_names()]


def _analyse(name: str, settings: Settings, redactor: Redactor, llm: LlmProvider) -> AnalysedLetter:
    """Analyse one letter. If that fails, the user gets nothing, so everything counts as missed."""
    data = (LETTERS_DIR / f"{name}.png").read_bytes()
    analysis: LetterAnalysis | None = None
    letter_text = ""
    with measure() as request:
        response = pipeline.analyze_letter(
            data, settings=settings, redactor=redactor, llm=llm, output_language="en"
        )
        analysis, letter_text = response.analysis, response.redacted_text
    score = score_letter(
        load_expected(name), analysis, letter_text, settings.grounding_min_similarity
    )
    return AnalysedLetter(name=name, score=score, request=request)


def score_letter(
    expected: ExpectedAnalysis,
    analysis: LetterAnalysis | None,
    letter_text: str,
    min_similarity: float,
) -> LetterScore:
    """Compare an analysis (None: there is none) with the letter's gold data.

    Descriptions are not compared, because wording can differ and still be right. A deadline
    is the same if its date is the same, or if it was read from the same place in the letter
    (then only its date is wrong). An action is the same if it comes from the same place.
    """
    letter = normalise_whitespace(letter_text)

    def same_place(gold_quote: str, source: SourceQuote) -> bool:
        gold_span = find_in_letter(gold_quote, letter, min_similarity)
        span = find_in_letter(source.text, letter, min_similarity)
        return gold_span is not None and span is not None and _overlap(gold_span, span)

    def same_deadline(gold: GoldDeadline, found: Deadline) -> bool:
        return gold.date == found.date or same_place(gold.quote, found.source)

    def same_action(gold: GoldAction, source: SourceQuote) -> bool:
        return any(same_place(quote, source) for quote in gold.quotes)

    deadlines = analysis.deadlines if analysis else []
    references = analysis.reference_numbers if analysis else []
    required_deadlines, optional_deadlines = _by_importance(expected.deadlines)
    return LetterScore(
        deadlines=compare(required_deadlines, optional_deadlines, deadlines, same_deadline),
        amounts=compare(
            *_by_importance(expected.amounts),
            analysis.amounts if analysis else [],
            lambda gold, amount: gold.value == amount.value,
        ),
        reference_numbers=compare(
            *_by_importance(expected.reference_numbers),
            references,
            # OCR moves the spaces inside long numbers; the digits are what must be right.
            lambda gold, found: _without_spaces(gold.number) == _without_spaces(found.text),
        ),
        actions=compare(
            *_by_importance(expected.actions),
            [action.source for action in analysis.required_actions] if analysis else [],
            same_action,
        ),
        exact_dates=sum(
            gold.date in {deadline.date for deadline in deadlines} for gold in required_deadlines
        ),
    )


def _by_importance[GoldT: GoldItem](items: list[GoldT]) -> tuple[list[GoldT], list[GoldT]]:
    """The items an analysis must have, and the optional ones."""
    return (
        [item for item in items if not item.optional],
        [item for item in items if item.optional],
    )


def _overlap(first: tuple[int, int], second: tuple[int, int]) -> bool:
    """True if two (start, end) spans share any text."""
    return first[0] < second[1] and second[0] < first[1]


def _without_spaces(text: str) -> str:
    """`text` with all whitespace removed."""
    return "".join(text.split())
