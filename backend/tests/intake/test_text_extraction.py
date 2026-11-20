"""Tests for the intake service: warnings, confidence, and image safety checks."""

import io

import pytest
from PIL import Image

from app.intake import text_extraction
from app.intake.errors import UnreadableFileError
from app.intake.text_extraction import build_warnings, extract_text
from app.schemas.letter import PageText

THRESHOLD = 85.0


def _ocr_page(number: int, confidence: float | None, text: str = "teksti") -> PageText:
    return PageText(page_number=number, source="ocr", text=text, ocr_confidence=confidence)


def _extract(data: bytes) -> object:
    return extract_text(
        data,
        max_upload_bytes=10 * 1024 * 1024,
        max_pdf_pages=10,
        ocr_timeout_seconds=60,
        low_confidence_threshold=THRESHOLD,
    )


def test_confident_pages_get_no_warning() -> None:
    assert build_warnings([_ocr_page(1, 93.0), _ocr_page(2, 90.0)], THRESHOLD) == []


def test_one_low_page_is_reported_even_if_the_average_is_fine() -> None:
    pages = [_ocr_page(1, 95.0), _ocr_page(2, 95.0), _ocr_page(3, 60.0)]

    [warning] = build_warnings(pages, THRESHOLD)

    assert warning.code == "low_ocr_confidence"
    assert "page 3 (60/100)" in warning.message
    assert "page 1" not in warning.message


def test_text_layer_pages_never_get_a_confidence_warning() -> None:
    page = PageText(page_number=1, source="text_layer", text="teksti", ocr_confidence=None)

    assert build_warnings([page], THRESHOLD) == []


def test_document_without_text_gets_a_no_text_warning() -> None:
    [warning] = build_warnings([_ocr_page(1, None, text="")], THRESHOLD)

    assert warning.code == "no_text_found"


def test_image_with_too_many_pixels_is_refused_before_decoding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Lower the limit instead of building a huge image: the check is the same.
    monkeypatch.setattr(text_extraction, "MAX_IMAGE_PIXELS", 100)
    buffer = io.BytesIO()
    Image.new("L", (20, 20), 255).save(buffer, format="PNG")

    with pytest.raises(UnreadableFileError, match="too many pixels"):
        _extract(buffer.getvalue())


def test_truncated_image_is_reported_as_damaged() -> None:
    buffer = io.BytesIO()
    Image.new("L", (200, 200), 255).save(buffer, format="PNG")
    truncated = buffer.getvalue()[:100]

    with pytest.raises(UnreadableFileError, match="damaged"):
        _extract(truncated)
