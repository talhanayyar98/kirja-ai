"""Tests for the Tesseract wrapper.

The parsing tests use hand-written Tesseract output, so they need no Tesseract. The
last test runs the real Tesseract (fin+eng) on a fixture letter.
"""

from typing import Any

import pytesseract
import pytest
from PIL import Image

from app.intake import ocr
from app.intake.errors import OcrTimeoutError
from tests.constants import FIXTURE_LETTERS_DIR


def _tesseract_rows(rows: list[tuple[int, int, int, str, float]]) -> dict[str, list[Any]]:
    """Build Tesseract's TSV-as-dict output from (block, paragraph, line, text, conf) rows."""
    return {
        "block_num": [row[0] for row in rows],
        "par_num": [row[1] for row in rows],
        "line_num": [row[2] for row in rows],
        "text": [row[3] for row in rows],
        "conf": [row[4] for row in rows],
    }


def test_layout_rows_without_text_are_ignored() -> None:
    output = _tesseract_rows([(1, 1, 1, "", -1), (1, 1, 1, "Maksa", 96.0), (1, 1, 1, "  ", 95.0)])

    words = ocr.words_from_tesseract_output(output)

    assert [word.text for word in words] == ["Maksa"]


def test_text_is_rebuilt_into_lines_and_paragraphs() -> None:
    output = _tesseract_rows(
        [
            (1, 1, 1, "Maksa", 96.0),
            (1, 1, 1, "summa", 94.0),
            (1, 1, 2, "viimeistään", 90.0),
            (1, 2, 1, "Kiitos", 88.0),
            (2, 1, 1, "Verohallinto", 97.0),
        ]
    )

    text = ocr.assemble_text(ocr.words_from_tesseract_output(output))

    assert text == "Maksa summa\nviimeistään\n\nKiitos\n\nVerohallinto"


def test_mean_confidence_averages_words() -> None:
    words = ocr.words_from_tesseract_output(
        _tesseract_rows([(1, 1, 1, "a", 90.0), (1, 1, 1, "b", 70.0), (1, 1, 1, "", -1)])
    )

    assert ocr.mean_confidence(words) == pytest.approx(80.0)


def test_no_words_means_no_confidence() -> None:
    assert ocr.mean_confidence([]) is None


def test_tesseract_timeout_becomes_a_user_facing_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def time_out(*args: object, **kwargs: object) -> None:
        raise RuntimeError("Tesseract process timeout")

    monkeypatch.setattr(pytesseract, "image_to_data", time_out)

    with pytest.raises(OcrTimeoutError):
        ocr.run_ocr(Image.new("L", (10, 10)), timeout_seconds=1)


def test_other_runtime_errors_are_not_disguised_as_timeouts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise RuntimeError("something else broke")

    monkeypatch.setattr(pytesseract, "image_to_data", fail)

    with pytest.raises(RuntimeError, match="something else broke"):
        ocr.run_ocr(Image.new("L", (10, 10)), timeout_seconds=1)


def test_real_tesseract_reads_a_clean_fixture_letter() -> None:
    page = Image.open(FIXTURE_LETTERS_DIR / "vero_payment_reminder.png")

    result = ocr.run_ocr(page, timeout_seconds=60)

    assert "Maksa summa viimeistään 15.3.2027." in result.text
    assert result.mean_confidence is not None
    assert result.mean_confidence > 90
