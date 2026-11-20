"""Letter contracts: the intake result and the response of POST /letters/analyze.

Phase 2 returns the redacted text plus the mapping that lets the user's browser show the
original values. The structured analysis (SourceQuote, Deadline, Amount, RequiredAction,
LetterAnalysis) is added in Phase 3.

Models that hold letter text or original values set hide_input_in_errors: otherwise a
validation error message would contain the offending value, and error messages can end
up in logs and tracebacks.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TextSource = Literal["text_layer", "ocr"]
WarningCode = Literal["low_ocr_confidence", "no_text_found"]

# Kinds of personal data that are replaced with placeholders before text leaves the server.
PiiType = Literal["HETU", "IBAN", "EMAIL", "PHONE", "ADDRESS", "NAME"]

_KEEP_VALUES_OUT_OF_ERRORS = ConfigDict(hide_input_in_errors=True)


class PageText(BaseModel):
    """The text of one page and where it came from."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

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
    """All text extracted from an uploaded letter, before redaction. Never sent anywhere."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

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


class Redaction(BaseModel):
    """One placeholder and the original value it replaced."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    placeholder: str = Field(examples=["[HETU_1]"])
    type: PiiType
    original: str


class AnalyzeLetterResponse(BaseModel):
    """The response of POST /letters/analyze."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    redacted_text: str = Field(
        description="The letter's text with personal data replaced by placeholders.",
    )
    pages: list[PageText] = Field(description="Per-page text, also redacted.")
    ocr_confidence: float | None = Field(
        description=(
            "Mean confidence over every OCR-recognised word in the document, 0-100. "
            "Null when no page needed OCR or no words were recognised."
        ),
    )
    warnings: list[ProcessingWarning]
    redactions: list[Redaction] = Field(
        description=(
            "Placeholder to original value, so the user's browser can show the real "
            "values. Exists only in this response; never stored or logged."
        ),
    )
    redaction_counts: dict[PiiType, int] = Field(
        description="Number of distinct values replaced, per type.",
    )
