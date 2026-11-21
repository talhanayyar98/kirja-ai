"""Tests for reading numbers (for amounts) out of letter text."""

from decimal import Decimal

import pytest

from app.extraction.finnish_numbers import find_numbers


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Maksamatta on 412,50 euroa.", Decimal("412.50")),
        ("Yhteensä 1 234,56 €", Decimal("1234.56")),
        ("Yhteensä 1\u00a0234,56 €", Decimal("1234.56")),  # no-break space, common in PDFs
        ("Yhteensä 1\u202f234 567,00 €", Decimal("1234567.00")),  # narrow no-break space
        ("Total 412.50 EUR", Decimal("412.50")),
        ("Vastike 250 €", Decimal("250")),
        ("€412,5", Decimal("412.5")),
    ],
)
def test_reads_finnish_and_decimal_point_amounts(text: str, expected: Decimal) -> None:
    assert find_numbers(text) == [expected]


def test_trailing_zeros_compare_equal() -> None:
    # The LLM may report 412.5 for the letter's "412,50"; Decimal treats them as equal.
    assert find_numbers("412,50 euroa") == [Decimal("412.5")]


def test_numbers_inside_dates_are_ignored() -> None:
    assert find_numbers("Maksa viimeistään 15.3.2027.") == []


def test_numbers_inside_placeholders_are_ignored() -> None:
    assert find_numbers("Maksa tilille [IBAN_1] summa 20,00 euroa.") == [Decimal("20.00")]


def test_finds_every_number_in_order() -> None:
    text = "verovuodelta 2025. Maksamatta on 412,50 euroa."

    assert find_numbers(text) == [Decimal("2025"), Decimal("412.50")]
