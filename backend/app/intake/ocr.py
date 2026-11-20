"""Tesseract (Finnish + English) wrapper that returns the text and its mean confidence.

OCR runs locally, inside the backend, so raw letters (with personal data) never leave
the server. One Tesseract run in TSV mode gives every word with its position and
confidence; the text is rebuilt from those words, so we do not pay for a second run.

pytesseract writes the image to a temporary file for the tesseract process and deletes
it in a `finally` block (verified in pytesseract 0.3.13). In Docker, /tmp is an
in-memory tmpfs, so even a crash mid-run leaves nothing on disk.
"""

import statistics
from dataclasses import dataclass
from typing import Any

import pytesseract
from PIL import Image

from app.intake.errors import OcrTimeoutError

# Finnish first: official letters are mostly Finnish, with some English passages.
OCR_LANGUAGES = "fin+eng"

# pytesseract signals a timeout with a plain RuntimeError carrying this exact message.
_PYTESSERACT_TIMEOUT_MESSAGE = "Tesseract process timeout"


@dataclass(frozen=True)
class OcrResult:
    """Text recognised on one image."""

    text: str
    # Mean word confidence on Tesseract's 0-100 scale; None when no words were found.
    mean_confidence: float | None
    word_count: int


@dataclass(frozen=True)
class RecognisedWord:
    """One word from Tesseract's output, with the layout numbers that place it."""

    block: int
    paragraph: int
    line: int
    text: str
    confidence: float


def run_ocr(image: Image.Image, timeout_seconds: int) -> OcrResult:
    """Recognise the text on `image` with Tesseract."""
    try:
        tesseract_output = pytesseract.image_to_data(
            image,
            lang=OCR_LANGUAGES,
            output_type=pytesseract.Output.DICT,
            timeout=timeout_seconds,
        )
    except RuntimeError as error:
        if str(error) != _PYTESSERACT_TIMEOUT_MESSAGE:
            raise
        raise OcrTimeoutError(
            "Reading the document took too long. Try a clearer or smaller image."
        ) from error

    words = words_from_tesseract_output(tesseract_output)
    return OcrResult(
        text=assemble_text(words),
        mean_confidence=mean_confidence(words),
        word_count=len(words),
    )


def words_from_tesseract_output(output: dict[str, list[Any]]) -> list[RecognisedWord]:
    """Keep the rows of Tesseract's TSV output that are actual words.

    Tesseract also emits rows for pages, blocks, paragraphs and lines; those have a
    confidence of -1 and no text.
    """
    words: list[RecognisedWord] = []
    for index, raw_text in enumerate(output["text"]):
        text = str(raw_text).strip()
        confidence = float(output["conf"][index])
        if not text or confidence < 0:
            continue
        words.append(
            RecognisedWord(
                block=int(output["block_num"][index]),
                paragraph=int(output["par_num"][index]),
                line=int(output["line_num"][index]),
                text=text,
                confidence=confidence,
            )
        )
    return words


def assemble_text(words: list[RecognisedWord]) -> str:
    """Rebuild the page text: words joined into lines, a blank line between paragraphs."""
    lines: list[str] = []
    current_line: tuple[int, int, int] | None = None
    current_paragraph: tuple[int, int] | None = None

    for word in words:
        line_key = (word.block, word.paragraph, word.line)
        paragraph_key = (word.block, word.paragraph)
        if line_key == current_line:
            lines[-1] = f"{lines[-1]} {word.text}"
            continue
        if current_paragraph is not None and paragraph_key != current_paragraph:
            lines.append("")
        lines.append(word.text)
        current_line, current_paragraph = line_key, paragraph_key

    return "\n".join(lines)


def mean_confidence(words: list[RecognisedWord]) -> float | None:
    """Average word confidence (0-100), or None if there are no words."""
    if not words:
        return None
    return statistics.fmean(word.confidence for word in words)
