"""Letter contracts returned by POST /letters/analyze.

Phase 1 returns only the extracted text and how reliable it is. The structured analysis
(SourceQuote, Deadline, Amount, RequiredAction, LetterAnalysis) is added in Phase 3.
"""

from typing import Literal

from pydantic import BaseModel, Field

TextSource = Literal["text_layer", "ocr"]
WarningCode = Literal["low_ocr_confidence", "no_text_found"]


class PageText(BaseModel):
    """The text of one page and where it came from."""

    page_number: int = Field(ge=1)
    # "text_layer": copied exactly from the PDF; "ocr": recognised by Tesseract.
    source: TextSource
    text: str
    ocr_confidence: float | None = Field(
        description=(
            "Mean Tesseract word confidence, 0-100. Null for text-layer pages and for "
            "pages where no words were recognised."
        ),
    )


class ProcessingWarning(BaseModel):
    """Something the user should know about the extracted text."""

    code: WarningCode
    message: str


class ExtractedText(BaseModel):
    """All text extracted from an uploaded letter."""

    # The pages' texts joined with a blank line between pages.
    text: str
    ocr_confidence: float | None = Field(
        description=(
            "Mean confidence over every OCR-recognised word in the document, 0-100. "
            "Null when no page needed OCR or no words were recognised."
        ),
    )
    pages: list[PageText]
    warnings: list[ProcessingWarning]
