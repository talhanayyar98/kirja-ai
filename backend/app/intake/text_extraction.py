"""Turns an uploaded file into page texts: the PDF text layer where it exists, OCR elsewhere.

This is the intake service that api/letters.py calls. It never stores the file: the
bytes, decoded images and texts live only in memory for the duration of the request.
"""

import io
import logging
from dataclasses import dataclass

from PIL import Image

from app.intake.errors import UnreadableFileError
from app.intake.file_validation import FileKind, validate_upload
from app.intake.image_preprocess import prepare_for_ocr
from app.intake.ocr import run_ocr
from app.intake.pdf_reader import read_pdf_pages
from app.schemas.letter import ExtractedText, PageText, ProcessingWarning

logger = logging.getLogger(__name__)

# Images with more pixels than this are refused before being decoded. A 48-megapixel
# phone photo is about 49 million pixels; a small compressed file can declare far more
# (a "decompression bomb") and would exhaust memory once decoded.
MAX_IMAGE_PIXELS = 60_000_000


@dataclass(frozen=True)
class _PageResult:
    """One page's text plus what is needed to compute document-level confidence."""

    page: PageText
    ocr_word_confidences_sum: float
    ocr_word_count: int


def extract_text(
    data: bytes,
    *,
    max_upload_bytes: int,
    max_pdf_pages: int,
    ocr_timeout_seconds: int,
    low_confidence_threshold: float,
) -> ExtractedText:
    """Validate the upload and return its text, per page, with warnings."""
    kind = validate_upload(data, max_upload_bytes)
    if kind is FileKind.PDF:
        results = _pages_from_pdf(data, max_pdf_pages, ocr_timeout_seconds)
    else:
        image = _open_image(data)
        results = [_page_from_ocr(1, image, ocr_timeout_seconds)]

    pages = [result.page for result in results]
    extracted = ExtractedText(
        text=join_page_texts(pages),
        ocr_confidence=_document_confidence(results),
        pages=pages,
        warnings=build_warnings(pages, low_confidence_threshold),
    )
    # Metadata only: the letter's text is personal data and is never logged.
    logger.info(
        "Letter text extracted",
        extra={
            "file_kind": kind.value,
            "size_bytes": len(data),
            "page_count": len(pages),
            "sources": [page.source for page in pages],
            "ocr_confidence": extracted.ocr_confidence,
            "warnings": [warning.code for warning in extracted.warnings],
        },
    )
    return extracted


def join_page_texts(pages: list[PageText]) -> str:
    """The whole letter: the pages' texts in order, a blank line between, empty pages left out."""
    return "\n\n".join(page.text for page in pages if page.text)


def _pages_from_pdf(data: bytes, max_pages: int, ocr_timeout_seconds: int) -> list[_PageResult]:
    """Text-layer pages are used as they are; image-only pages go through OCR."""
    results: list[_PageResult] = []
    for pdf_page in read_pdf_pages(data, max_pages):
        if pdf_page.text_layer is not None:
            results.append(_page_from_text_layer(pdf_page.page_number, pdf_page.text_layer))
        elif pdf_page.image is not None:
            results.append(
                _page_from_ocr(pdf_page.page_number, pdf_page.image, ocr_timeout_seconds)
            )
    return results


def _page_from_text_layer(page_number: int, text: str) -> _PageResult:
    """A page whose exact text came from the PDF; no OCR confidence applies."""
    page = PageText(page_number=page_number, source="text_layer", text=text, ocr_confidence=None)
    return _PageResult(page=page, ocr_word_confidences_sum=0.0, ocr_word_count=0)


def _page_from_ocr(page_number: int, image: Image.Image, timeout_seconds: int) -> _PageResult:
    """Clean the image up, run OCR, and record the result."""
    ocr = run_ocr(prepare_for_ocr(image), timeout_seconds)
    page = PageText(
        page_number=page_number,
        source="ocr",
        text=ocr.text,
        ocr_confidence=ocr.mean_confidence,
    )
    confidences_sum = (ocr.mean_confidence or 0.0) * ocr.word_count
    return _PageResult(
        page=page, ocr_word_confidences_sum=confidences_sum, ocr_word_count=ocr.word_count
    )


def _open_image(data: bytes) -> Image.Image:
    """Decode a PNG or JPEG, refusing damaged files and oversized images."""
    try:
        # Image.open reads only the header; pixels are decoded by load() below, after
        # the size check, so an oversized image is refused before using the memory.
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > MAX_IMAGE_PIXELS:
            raise UnreadableFileError(
                "The image has too many pixels to process. Upload a smaller photo."
            )
        image.load()
    except (OSError, Image.DecompressionBombError) as error:
        raise UnreadableFileError("The image could not be read. It may be damaged.") from error
    return image


def _document_confidence(results: list[_PageResult]) -> float | None:
    """Mean confidence over every OCR word in the document, weighting pages by word count."""
    total_words = sum(result.ocr_word_count for result in results)
    if total_words == 0:
        return None
    return sum(result.ocr_word_confidences_sum for result in results) / total_words


def build_warnings(
    pages: list[PageText], low_confidence_threshold: float
) -> list[ProcessingWarning]:
    """Warn about pages whose OCR text may be unreliable, and about documents with no text.

    Checked per page so that one bad page in an otherwise clean letter is not hidden by
    the document-wide average.
    """
    warnings: list[ProcessingWarning] = []
    low_pages = [
        page
        for page in pages
        if page.ocr_confidence is not None and page.ocr_confidence < low_confidence_threshold
    ]
    if low_pages:
        warnings.append(_low_confidence_warning(low_pages))
    if not any(page.text.strip() for page in pages):
        warnings.append(
            ProcessingWarning(
                code="no_text_found",
                message="No text was found. Check that the photo shows the letter clearly.",
            )
        )
    return warnings


def _low_confidence_warning(low_pages: list[PageText]) -> ProcessingWarning:
    """One warning naming every low-confidence page and its score."""
    details = ", ".join(
        f"page {page.page_number} ({page.ocr_confidence or 0.0:.0f}/100)" for page in low_pages
    )
    return ProcessingWarning(
        code="low_ocr_confidence",
        message=(
            f"The text may be unreliable: OCR confidence is low on {details}. "
            "A sharper, well-lit photo taken straight on usually helps."
        ),
    )
