"""Reads a PDF page by page: uses the text layer when it is meaningful, else renders the page.

Why per page: a letter PDF can mix a digitally created page (exact text layer) with a
scanned attachment (only an image). Deciding per page uses the exact text wherever it
exists and falls back to OCR only where it must.

pypdfium2 is used because its licence is permissive (PyMuPDF, the common alternative,
is AGPL). The PDF is opened from bytes in memory; nothing is written to disk.
"""

from dataclasses import dataclass

import pypdfium2 as pdfium
from PIL import Image

from app.intake.errors import TooManyPagesError, UnreadableFileError

# PDF coordinates are in points: 72 per inch.
POINTS_PER_INCH = 72

# Tesseract is most accurate on text scanned at around 300 DPI.
RENDER_DPI = 300

# Upper bound for a rendered page's longer side. An A4 page at 300 DPI is 3508 pixels
# tall; the cap stops a PDF that declares an absurd page size from exhausting memory.
MAX_RENDER_SIDE_PIXELS = 4200

# A text layer with fewer letters than this is treated as absent. Scanned PDFs often
# carry an empty layer or a few stray characters, which must not hide the real content.
MIN_TEXT_LAYER_LETTERS = 40


@dataclass(frozen=True)
class PdfPage:
    """One page: either its text layer or, when that is not meaningful, a rendered image."""

    page_number: int
    text_layer: str | None
    image: Image.Image | None


def read_pdf_pages(data: bytes, max_pages: int) -> list[PdfPage]:
    """Open the PDF in `data` and return each page's text layer or rendered image."""
    document = _open_document(data)
    try:
        page_count = len(document)
        if page_count == 0:
            raise UnreadableFileError("The PDF has no pages.")
        if page_count > max_pages:
            raise TooManyPagesError(
                f"The PDF has {page_count} pages; the limit is {max_pages}. "
                "Upload only the pages of the letter itself."
            )
        return [_read_page(document, index) for index in range(page_count)]
    finally:
        # pdfium allocates native memory; release it now rather than at garbage collection.
        document.close()


def _open_document(data: bytes) -> pdfium.PdfDocument:
    """Open a PDF from bytes, turning pdfium's errors into a message for the user."""
    try:
        return pdfium.PdfDocument(data)
    except pdfium.PdfiumError as error:
        raise UnreadableFileError(
            "The PDF could not be opened. It may be damaged or password-protected."
        ) from error


def _read_page(document: pdfium.PdfDocument, index: int) -> PdfPage:
    """Return one page's meaningful text layer, or render it for OCR."""
    page = document[index]
    try:
        text = _text_layer(page)
        if has_meaningful_text(text):
            return PdfPage(page_number=index + 1, text_layer=text, image=None)
        return PdfPage(page_number=index + 1, text_layer=None, image=_render(page))
    finally:
        page.close()


def _text_layer(page: pdfium.PdfPage) -> str:
    """Return the page's embedded text, with line endings normalised to \\n."""
    text_page = page.get_textpage()
    try:
        text: str = text_page.get_text_bounded()
    finally:
        text_page.close()
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def has_meaningful_text(text: str) -> bool:
    """True if `text` has enough letters to be a real text layer rather than noise."""
    letter_count = sum(1 for character in text if character.isalpha())
    return letter_count >= MIN_TEXT_LAYER_LETTERS


def render_scale(width_points: float, height_points: float) -> float:
    """Scale factor for rendering at RENDER_DPI, reduced if the page would be too large."""
    scale = RENDER_DPI / POINTS_PER_INCH
    longer_side_pixels = max(width_points, height_points) * scale
    if longer_side_pixels > MAX_RENDER_SIDE_PIXELS:
        scale *= MAX_RENDER_SIDE_PIXELS / longer_side_pixels
    return scale


def _render(page: pdfium.PdfPage) -> Image.Image:
    """Render the page to a Pillow image for OCR."""
    width_points, height_points = page.get_size()
    bitmap = page.render(scale=render_scale(width_points, height_points))
    try:
        # to_pil() may share memory with the bitmap, so copy before the bitmap is freed.
        image: Image.Image = bitmap.to_pil()
        return image.copy()
    finally:
        bitmap.close()
