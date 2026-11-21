"""Tests for grounding: every extracted item is checked against the letter, no LLM involved.

The letter below is a FICTIONAL, already redacted payment reminder in the same shape as
eval/fixtures/letters/vero_payment_reminder.txt.
"""

import datetime
import logging
from decimal import Decimal
from typing import Any

import pytest

from app.extraction.grounding import find_in_letter, ground_extraction, normalise_whitespace
from app.schemas.extraction import LetterExtraction
from app.schemas.letter import LetterAnalysis

LETTER = """KUVITTEELLINEN TESTIKIRJE - FICTIONAL TEST LETTER

Verohallinto
MAKSUMUISTUTUS

Päiväys 3.2.2027

[NAME_1]
[ADDRESS_1]

tiedoissamme on maksamatonta jäännösveroa
verovuodelta 2025. Maksamatta on 412,50 euroa.

Maksa summa viimeistään 15.3.2027.
Käytä maksaessasi viitenumeroa 1234 5678 9012 3.

Jos haluat maksaa erissä, ota yhteyttä 1.3.2027 mennessä.
"""

# The same letter as OCR might read it: umlauts lost on one line.
OCR_LETTER = LETTER.replace(
    "Maksa summa viimeistään 15.3.2027.", "Maksa summa viimeistaan 15.3.2027."
)

THRESHOLD = 90.0


def _deadline(quote: str, date: str = "2027-03-15", description: str = "Pay") -> dict[str, Any]:
    return {"date": date, "description": description, "source_quote": quote}


def _amount(quote: str, value: float = 412.5) -> dict[str, Any]:
    return {"value": value, "currency": "EUR", "description": "Unpaid tax", "source_quote": quote}


def _action(quote: str, deadline_index: int | None = None) -> dict[str, Any]:
    return {"action": "Pay the tax", "deadline_index": deadline_index, "source_quote": quote}


def _ground(letter: str = LETTER, **fields: object) -> LetterAnalysis:
    extraction = LetterExtraction.model_validate(
        {
            "sender": "Verohallinto",
            "letter_type": "payment reminder",
            "summary": "You have unpaid tax.",
            "deadlines": [],
            "amounts": [],
            "reference_numbers": [],
            "required_actions": [],
            "uncertainties": [],
            **fields,
        }
    )
    return ground_extraction(extraction, letter, THRESHOLD)


# --- Finding quotes ---------------------------------------------------------------


def test_exact_quote_is_verified() -> None:
    analysis = _ground(deadlines=[_deadline("Maksa summa viimeistään 15.3.2027.")])

    [deadline] = analysis.deadlines
    assert deadline.source.verified
    assert deadline.source.text == "Maksa summa viimeistään 15.3.2027."
    assert analysis.uncertainties == []


def test_quote_matches_across_line_breaks_and_extra_spaces() -> None:
    quote = "verovuodelta  2025. Maksamatta\non 412,50 euroa."

    analysis = _ground(amounts=[_amount(quote)])

    assert analysis.amounts[0].source.text == "verovuodelta 2025. Maksamatta on 412,50 euroa."


def test_quote_that_fixes_an_ocr_error_is_verified_and_shows_the_letters_text() -> None:
    # The model wrote "viimeistään" although the OCR text says "viimeistaan".
    analysis = _ground(OCR_LETTER, deadlines=[_deadline("Maksa summa viimeistään 15.3.2027.")])

    [deadline] = analysis.deadlines
    assert deadline.source.text == "Maksa summa viimeistaan 15.3.2027."


def test_invented_quote_is_moved_to_uncertainties() -> None:
    analysis = _ground(deadlines=[_deadline("Maksa vero viimeistään 15.3.2027 pankkiin.")])

    assert analysis.deadlines == []
    [uncertainty] = analysis.uncertainties
    assert "Could not confirm the deadline" in uncertainty
    assert "Maksa vero viimeistään 15.3.2027 pankkiin." in uncertainty


def test_translated_quote_is_not_accepted() -> None:
    analysis = _ground(deadlines=[_deadline("Pay the amount by 15.3.2027.")])

    assert analysis.deadlines == []


@pytest.mark.parametrize("quote", ["", "   "])
def test_empty_quote_is_not_accepted(quote: str) -> None:
    analysis = _ground(deadlines=[_deadline(quote)])

    assert analysis.deadlines == []
    assert len(analysis.uncertainties) == 1


def test_quote_stopping_inside_a_word_is_widened_to_the_whole_word() -> None:
    letter = normalise_whitespace(LETTER)

    span = find_in_letter("Maksamatta on 412,5", letter, THRESHOLD)

    assert span is not None
    assert letter[span[0] : span[1]] == "Maksamatta on 412,50"


def test_similarity_below_the_threshold_is_rejected() -> None:
    letter = normalise_whitespace(LETTER)
    # Four characters changed in a 34-character quote: similarity about 88.
    quote = "Maksa summa viimeistaan 15.3.2O2?."

    assert find_in_letter(quote, letter, THRESHOLD) is None
    assert find_in_letter(quote, letter, 80.0) is not None


# --- Deadlines: the date comes from the letter -------------------------------------


def test_wrong_llm_date_is_replaced_by_the_letters_date(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING)

    analysis = _ground(
        deadlines=[_deadline("Maksa summa viimeistään 15.3.2027.", date="2027-03-14")]
    )

    [deadline] = analysis.deadlines
    assert deadline.date == datetime.date(2027, 3, 15)
    [record] = [r for r in caplog.records if "differs from the letter" in r.getMessage()]
    assert vars(record)["difference_days"] == -1


def test_changed_digit_in_the_quote_still_gives_the_letters_date() -> None:
    # Fuzzy matching accepts this quote (one digit differs, similarity about 97); the date
    # must still be read from the letter, never from the quote.
    analysis = _ground(
        deadlines=[_deadline("Maksa summa viimeistään 16.3.2027.", date="2027-03-16")]
    )

    [deadline] = analysis.deadlines
    assert deadline.date == datetime.date(2027, 3, 15)
    assert deadline.source.text == "Maksa summa viimeistään 15.3.2027."


def test_deadline_quote_without_a_date_is_moved_to_uncertainties() -> None:
    analysis = _ground(deadlines=[_deadline("Käytä maksaessasi viitenumeroa 1234 5678 9012 3.")])

    assert analysis.deadlines == []
    assert "no single clear date" in analysis.uncertainties[0]


def test_two_dates_in_the_quote_use_the_llms_date_when_it_is_one_of_them() -> None:
    # The LLM's date wins even over the date next to "viimeistään": both are written in
    # the letter, and the model read the whole letter, not just this sentence.
    letter = "Toimita selvitys 3.2.2027 alkaen, maksa viimeistään 15.3.2027."

    analysis = _ground(letter, deadlines=[_deadline(letter, date="2027-02-03")])

    assert analysis.deadlines[0].date == datetime.date(2027, 2, 3)


def test_two_dates_and_a_wrong_llm_date_use_the_date_next_to_a_deadline_word() -> None:
    letter = "Päätös 3.2.2027: maksa viimeistään 15.3.2027."

    analysis = _ground(letter, deadlines=[_deadline(letter, date="2027-03-16")])

    assert analysis.deadlines[0].date == datetime.date(2027, 3, 15)


def test_two_dates_without_a_clear_deadline_are_moved_to_uncertainties() -> None:
    letter = "Päätös 3.2.2027 ja muutos 5.2.2027."

    analysis = _ground(letter, deadlines=[_deadline(letter, date="2027-03-16")])

    assert analysis.deadlines == []


# --- Amounts: the number must be in the quote ---------------------------------------


def test_amount_is_verified_with_the_letters_value() -> None:
    analysis = _ground(amounts=[_amount("verovuodelta 2025. Maksamatta on 412,50 euroa.")])

    [amount] = analysis.amounts
    assert amount.value == Decimal("412.50")
    assert str(amount.value) == "412.50"
    assert amount.currency == "EUR"


def test_amount_whose_number_is_not_in_the_quote_is_moved_to_uncertainties() -> None:
    analysis = _ground(amounts=[_amount("Maksamatta on 412,50 euroa.", value=421.50)])

    assert analysis.amounts == []
    assert "421.5 EUR" in analysis.uncertainties[0]


def test_amount_quoting_the_wrong_sentence_is_moved_to_uncertainties() -> None:
    analysis = _ground(amounts=[_amount("Maksa summa viimeistään 15.3.2027.")])

    assert analysis.amounts == []


# --- Reference numbers --------------------------------------------------------------


def test_reference_number_is_verified_without_trailing_punctuation() -> None:
    analysis = _ground(reference_numbers=["1234 5678 9012 3"])

    assert [quote.text for quote in analysis.reference_numbers] == ["1234 5678 9012 3"]


def test_shortened_reference_number_is_shown_in_full() -> None:
    # The model dropped the last digit group; the user must see the whole number.
    analysis = _ground(reference_numbers=["1234 5678 9012"])

    assert [quote.text for quote in analysis.reference_numbers] == ["1234 5678 9012 3"]


def test_reference_number_with_one_wrong_digit_shows_the_letters_number() -> None:
    analysis = _ground(reference_numbers=["1234 5678 9012 8"])

    assert [quote.text for quote in analysis.reference_numbers] == ["1234 5678 9012 3"]


def test_invented_reference_number_is_moved_to_uncertainties() -> None:
    analysis = _ground(reference_numbers=["RF18 5390 0754 7034"])

    assert analysis.reference_numbers == []
    assert "RF18 5390 0754 7034" in analysis.uncertainties[0]


# --- Actions and their deadline links ----------------------------------------------


def test_action_keeps_its_deadline_link() -> None:
    analysis = _ground(
        deadlines=[_deadline("Maksa summa viimeistään 15.3.2027.")],
        required_actions=[_action("Maksa summa viimeistään 15.3.2027.", deadline_index=0)],
    )

    [action] = analysis.required_actions
    assert action.deadline_ref == 0
    assert analysis.deadlines[action.deadline_ref].date == datetime.date(2027, 3, 15)


def test_deadline_links_are_renumbered_when_a_deadline_is_removed() -> None:
    analysis = _ground(
        deadlines=[
            _deadline("An invented deadline 1.1.2027."),
            _deadline("ota yhteyttä 1.3.2027 mennessä.", date="2027-03-01"),
        ],
        required_actions=[
            _action("Jos haluat maksaa erissä, ota yhteyttä 1.3.2027 mennessä.", deadline_index=1),
            _action("Maksa summa viimeistään 15.3.2027.", deadline_index=0),
        ],
    )

    assert [deadline.date for deadline in analysis.deadlines] == [datetime.date(2027, 3, 1)]
    # The link to the second deadline now points at position 0; the link to the removed
    # deadline is dropped, and the removed deadline is listed under uncertainties.
    assert [action.deadline_ref for action in analysis.required_actions] == [0, None]
    assert len(analysis.uncertainties) == 1


def test_invented_action_is_moved_to_uncertainties() -> None:
    analysis = _ground(required_actions=[_action("Lähetä kuitti meille sähköpostilla.")])

    assert analysis.required_actions == []
    assert "Could not confirm the action" in analysis.uncertainties[0]


# --- The analysis as a whole -------------------------------------------------------


def test_models_own_uncertainties_come_first() -> None:
    analysis = _ground(
        uncertainties=["The letter does not say how to pay in instalments."],
        reference_numbers=["9999 9999"],
    )

    assert analysis.uncertainties[0] == "The letter does not say how to pay in instalments."
    assert len(analysis.uncertainties) == 2


def test_labels_and_summary_are_passed_through() -> None:
    analysis = _ground()

    assert analysis.sender == "Verohallinto"
    assert analysis.letter_type == "payment reminder"
    assert analysis.summary == "You have unpaid tax."


def test_only_counts_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)

    _ground(
        deadlines=[_deadline("Maksa summa viimeistään 15.3.2027.")],
        reference_numbers=["9999 9999"],
    )

    [record] = [r for r in caplog.records if r.getMessage() == "Extraction grounded"]
    assert vars(record)["verified"] == {"deadlines": 1}
    assert vars(record)["unverified"] == {"reference_numbers": 1}
    logged = " ".join(f"{r.getMessage()} {vars(r)}" for r in caplog.records)
    assert "Maksa summa" not in logged
    assert "9999" not in logged
