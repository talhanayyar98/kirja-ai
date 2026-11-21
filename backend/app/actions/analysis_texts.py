"""Reads and replaces every text field of a LetterAnalysis, in one place.

The reply draft needs the analysis's texts twice: to redact them again before they are
sent to the LLM, and to collect the numbers and placeholders the draft may use. Both go
through map_texts, so the list of text fields is written once and a field added to
LetterAnalysis later cannot be redacted but forgotten by the check, or the other way
round.

A text field is every string: the sender, the letter type, the summary, every
description, action, quote, reference number, currency and uncertainty. Dates, amounts'
values, indexes and the verified flags are not strings and are left as they are.
"""

from collections.abc import Callable

from app.schemas.letter import LetterAnalysis, SourceQuote

TextTransform = Callable[[str], str]


def map_texts(analysis: LetterAnalysis, transform: TextTransform) -> LetterAnalysis:
    """A copy of `analysis` with `transform` applied to every text field."""

    def optional(text: str | None) -> str | None:
        return None if text is None else transform(text)

    def quote(source: SourceQuote) -> SourceQuote:
        return source.model_copy(update={"text": transform(source.text)})

    return LetterAnalysis(
        sender=optional(analysis.sender),
        letter_type=optional(analysis.letter_type),
        summary=transform(analysis.summary),
        deadlines=[
            deadline.model_copy(
                update={
                    "description": transform(deadline.description),
                    "source": quote(deadline.source),
                }
            )
            for deadline in analysis.deadlines
        ],
        amounts=[
            amount.model_copy(
                update={
                    "currency": transform(amount.currency),
                    "description": transform(amount.description),
                    "source": quote(amount.source),
                }
            )
            for amount in analysis.amounts
        ],
        reference_numbers=[quote(reference) for reference in analysis.reference_numbers],
        required_actions=[
            action.model_copy(
                update={"action": transform(action.action), "source": quote(action.source)}
            )
            for action in analysis.required_actions
        ],
        uncertainties=[transform(uncertainty) for uncertainty in analysis.uncertainties],
    )


def all_texts(analysis: LetterAnalysis) -> list[str]:
    """Every text field of `analysis`, in a fixed order."""
    texts: list[str] = []

    def collect(text: str) -> str:
        texts.append(text)
        return text

    map_texts(analysis, collect)
    return texts
