"""Tests for scoring a letter's analysis, on a made-up letter."""

import datetime
from decimal import Decimal

from app.extraction.grounding import ground_extraction
from app.schemas.extraction import LetterExtraction
from app.schemas.letter import Amount, Deadline, LetterAnalysis, RequiredAction, SourceQuote
from eval.extraction_eval import AnalysedLetter, LetterScore, score_letter
from eval.gold import ExpectedAnalysis, GoldAction, GoldAmount, GoldDeadline, GoldReference
from eval.measurement import measure
from eval.metrics import FieldCounts
from tests.llm_fakes import extraction_json

LETTER = """Toimita vuokrasopimus viimeistään 28.4.2027.
Maksa 412,50 euroa viimeistään 15.3.2027.
Viitenumero 1234 5678 9.
Ystävällisin terveisin"""

EXPECTED = ExpectedAnalysis(
    deadlines=[
        GoldDeadline(date=datetime.date(2027, 4, 28), quote="viimeistään 28.4.2027"),
        GoldDeadline(date=datetime.date(2027, 3, 15), quote="viimeistään 15.3.2027"),
    ],
    amounts=[GoldAmount(value=Decimal("412.50"))],
    reference_numbers=[GoldReference(number="1234 5678 9")],
    actions=[
        GoldAction(quotes=["Toimita vuokrasopimus"]),
        GoldAction(quotes=["Maksa 412,50 euroa"]),
    ],
)


def _quote(text: str) -> SourceQuote:
    return SourceQuote(text=text, verified=True)


def _deadline(date: datetime.date, quote: str) -> Deadline:
    return Deadline(date=date, description="Do it", source=_quote(quote))


def _action(quote: str) -> RequiredAction:
    return RequiredAction(action="Do it", deadline_ref=None, source=_quote(quote))


def _analysis(
    deadlines: list[Deadline],
    amounts: list[Amount],
    references: list[SourceQuote],
    actions: list[RequiredAction],
) -> LetterAnalysis:
    return LetterAnalysis(
        sender=None,
        letter_type=None,
        summary="",
        deadlines=deadlines,
        amounts=amounts,
        reference_numbers=references,
        required_actions=actions,
        uncertainties=[],
    )


def _score(analysis: LetterAnalysis | None) -> LetterScore:
    return score_letter(EXPECTED, analysis, LETTER, min_similarity=90)


def test_a_complete_analysis_scores_everything() -> None:
    score = _score(
        _analysis(
            [
                _deadline(
                    datetime.date(2027, 4, 28), "Toimita vuokrasopimus viimeistään 28.4.2027."
                ),
                _deadline(datetime.date(2027, 3, 15), "viimeistään 15.3.2027."),
            ],
            [Amount(value=Decimal("412.5"), description="Tax", source=_quote("412,50 euroa"))],
            # OCR moved the space; the digits are the same.
            [_quote("1234 56789")],
            [
                _action("Toimita vuokrasopimus viimeistään 28.4.2027."),
                _action("Maksa 412,50 euroa"),
            ],
        )
    )
    assert score.deadlines == FieldCounts(2, 2, 2, 2)
    assert score.exact_dates == 2
    assert score.amounts == score.reference_numbers == FieldCounts(1, 1, 1, 1)
    assert score.actions == FieldCounts(2, 2, 2, 2)


def test_a_deadline_with_the_wrong_date_is_found_but_not_exact() -> None:
    score = _score(
        _analysis(
            [_deadline(datetime.date(2027, 4, 26), "viimeistään 28.4.2027.")],
            [],
            [],
            [],
        )
    )
    assert score.deadlines == FieldCounts(expected=2, found=1, extracted=1, correct=1)
    assert score.exact_dates == 0


def test_an_action_from_another_place_is_wrong() -> None:
    score = _score(_analysis([], [], [], [_action("Ystävällisin terveisin")]))
    assert score.actions == FieldCounts(expected=2, found=0, extracted=1, correct=0)


def test_a_failed_analysis_misses_everything() -> None:
    score = _score(None)
    assert score.deadlines == FieldCounts(expected=2)
    assert score.actions == FieldCounts(expected=2)


def test_grounding_counts_come_from_what_the_app_logs() -> None:
    extraction = LetterExtraction.model_validate_json(
        extraction_json(reference_numbers=["1234 5678 9", "7777 7777"])
    )
    with measure() as request:
        ground_extraction(extraction, LETTER, min_similarity=90)
    letter = AnalysedLetter(name="fake", score=_score(None), request=request)
    assert letter.quote_count("verified") == 1
    assert letter.quote_count("unverified") == 1
