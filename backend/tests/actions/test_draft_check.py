"""Tests for the check that a draft uses only numbers and placeholders from the analysis."""

import pytest

from app.actions.draft_check import allowed_numbers, check_draft
from tests.analysis_builders import vero_analysis


@pytest.mark.parametrize(
    "text",
    [
        # The analysis's own wording.
        "Maksa 412,50 euroa viimeistään 15.3.2027 viitenumerolla 1234 5678 9012 3.",
        # Zero-padded dates, other date orders and amount formats.
        "Pay €412.50 by 15.03.2027 (March 15, 2027).",
        "Pay 412.5 euros.",
        # The reference number without its spaces.
        "Viitenumero: 1234567890123",
        # A placeholder the analysis has, and its digit is not read as a number.
        "Maksa tilille [IBAN_1].",
        # Arabic-Indic digits are compared by value: this is 15.3.2027.
        "ادفع قبل \u0661\u0665.\u0663.\u0662\u0660\u0662\u0667",
        # No numbers at all.
        "Ystävällisin terveisin\n(nimesi)",
    ],
)
def test_numbers_and_placeholders_from_the_analysis_pass(text: str) -> None:
    check = check_draft([text], vero_analysis())

    assert check.is_valid, check.problems()


def test_an_invented_reference_number_is_found() -> None:
    check = check_draft(["Viitenumero: 9876 5432 1098 7"], vero_analysis())

    assert not check.is_valid
    assert check.unknown_numbers == ("9876", "5432", "1098", "7")
    assert check.problems()[0] == "It contains the number 9876, which is not in the analysis."


def test_a_date_on_the_draft_itself_is_found() -> None:
    check = check_draft(["Helsingissä 21.11.2026"], vero_analysis())

    assert check.unknown_numbers == ("21", "11", "2026")


def test_an_invented_phone_number_is_found() -> None:
    check = check_draft(["Soita numeroon 029 497 000."], vero_analysis())

    assert check.unknown_numbers == ("029", "497", "000")


def test_a_number_from_the_translation_is_checked_too() -> None:
    check = check_draft(["Maksa viimeistään 15.3.2027.", "Pay within 30 days."], vero_analysis())

    assert check.unknown_numbers == ("30",)


def test_each_unknown_number_is_reported_once() -> None:
    check = check_draft(["Pay 99 euros.", "Maksa 99 euroa."], vero_analysis())

    assert check.unknown_numbers == ("99",)


def test_a_placeholder_that_is_not_in_the_analysis_is_found() -> None:
    check = check_draft(["Lähettäjä: [NAME_1], tili [IBAN_2]"], vero_analysis())

    assert check.unknown_placeholders == ("[NAME_1]", "[IBAN_2]")
    assert check.unknown_numbers == ()
    assert check.problems() == [
        "It contains the placeholder [NAME_1], which is not in the analysis.",
        "It contains the placeholder [IBAN_2], which is not in the analysis.",
    ]


def test_a_count_stated_in_an_uncertainty_is_allowed() -> None:
    analysis = vero_analysis(uncertainties=["The letter gives 14 days to object."])

    assert check_draft(["Within 14 days."], analysis).is_valid


def test_allowed_numbers_include_dates_amounts_and_whole_reference_numbers() -> None:
    numbers = allowed_numbers(vero_analysis(summary="", uncertainties=[]))

    assert {15, 3, 2027, 1, 4} <= numbers
    assert {412, 50, 5} <= numbers
    assert 1234567890123 in numbers
    assert 99 not in numbers
