"""Tests for reading PDFs: text layer when meaningful, rendered image otherwise."""

import pytest

from app.intake.errors import TooManyPagesError, UnreadableFileError
from app.intake.pdf_reader import (
    MAX_RENDER_SIDE_PIXELS,
    MIN_TEXT_LAYER_LETTERS,
    has_meaningful_text,
    read_pdf_pages,
    render_scale,
)
from tests.constants import FAKE_PDF_PASSWORD, FIXTURE_LETTERS_DIR
from tests.pdf_builders import text_pdf


def test_text_layer_is_used_when_present() -> None:
    data = (FIXTURE_LETTERS_DIR / "vero_payment_reminder_text_layer.pdf").read_bytes()

    [page] = read_pdf_pages(data, max_pages=10)

    assert page.image is None
    assert page.text_layer is not None
    assert "Maksa summa viimeistään 15.3.2027." in page.text_layer


def test_scanned_page_is_rendered_at_300_dpi() -> None:
    data = (FIXTURE_LETTERS_DIR / "vero_payment_reminder_scanned.pdf").read_bytes()

    [page] = read_pdf_pages(data, max_pages=10)

    assert page.text_layer is None
    assert page.image is not None
    # An A4 page at 300 DPI is 2480 x 3508 pixels (allowing for rounding).
    assert page.image.width == pytest.approx(2480, abs=2)
    assert page.image.height == pytest.approx(3508, abs=2)


def test_each_page_is_decided_separately() -> None:
    long_line = "Tämä sivu sisältää oikeaa tekstiä, joka on tarpeeksi pitkä."
    data = text_pdf([[long_line], ["3"]])

    first, second = read_pdf_pages(data, max_pages=10)

    assert first.text_layer == long_line
    # The second page has a single stray character, so it is rendered for OCR instead.
    assert second.text_layer is None
    assert second.image is not None
    assert second.page_number == 2


def test_too_many_pages_are_rejected() -> None:
    data = text_pdf([["sivu yksi"], ["sivu kaksi"]])

    with pytest.raises(TooManyPagesError, match="2 pages"):
        read_pdf_pages(data, max_pages=1)


def test_password_protected_pdf_is_rejected() -> None:
    data = text_pdf([["salattu"]], password=FAKE_PDF_PASSWORD)

    with pytest.raises(UnreadableFileError, match="password"):
        read_pdf_pages(data, max_pages=10)


def test_damaged_pdf_is_rejected() -> None:
    with pytest.raises(UnreadableFileError):
        read_pdf_pages(b"%PDF-1.7\nthis is not really a pdf", max_pages=10)


def test_a_few_stray_characters_are_not_a_meaningful_text_layer() -> None:
    assert not has_meaningful_text("1/2  -  ")


def test_meaningful_text_needs_the_minimum_number_of_letters() -> None:
    # Only letters count (ä included); digits, spaces and punctuation do not.
    just_enough = "ä" * MIN_TEXT_LAYER_LETTERS
    one_short = "ä" * (MIN_TEXT_LAYER_LETTERS - 1) + " 15.3.2027"

    assert has_meaningful_text(just_enough)
    assert not has_meaningful_text(one_short)


def test_rendering_is_capped_for_huge_page_sizes() -> None:
    # A page that declares itself 5 metres tall (14400 points) must not render at 300 DPI.
    scale = render_scale(width_points=595, height_points=14400)

    assert 14400 * scale == pytest.approx(MAX_RENDER_SIDE_PIXELS)
