"""Letter contracts: the intake result and the response of POST /letters/analyze.

The response carries the redacted text, the mapping that lets the user's browser show the
original values, and the structured analysis (LetterAnalysis). Every fact in the analysis
has been checked against the letter by extraction/grounding.py; what the LLM returns
before that check has its own models, in schemas/extraction.py.

Models that hold letter text or original values set hide_input_in_errors: otherwise a
validation error message would contain the offending value, and error messages can end
up in logs and tracebacks.

The analysis also comes back as input: POST /chat (and later the actions) receive it
unchanged from the browser. Every model here therefore has one JSON schema for both
directions, the response one, instead of FastAPI's separate "-Input" and "-Output"
schemas. In it, fields with a default (SourceQuote.verified, Amount.currency) are
required, which matches what the browser sends back: it always has them.
"""

import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TextSource = Literal["text_layer", "ocr"]
WarningCode = Literal["low_ocr_confidence", "no_text_found"]

# Kinds of personal data that are replaced with placeholders before text leaves the server.
PiiType = Literal["HETU", "IBAN", "EMAIL", "PHONE", "ADDRESS", "NAME"]

# Languages the explanation can be written in, as ISO 639-1 codes. Finland's two official
# languages, English, and languages widely spoken by people who move to Finland. Adding
# one means adding it here, its name in extraction/extractor.py and its refusal text in
# chat/refusals.py (a test checks that every language has one).
OutputLanguage = Literal["en", "fi", "sv", "uk", "ru", "et", "ar"]

_LETTER_MODEL_CONFIG = ConfigDict(
    hide_input_in_errors=True,
    json_schema_mode_override="serialization",
    json_schema_serialization_defaults_required=True,
)


class PageText(BaseModel):
    """The text of one page and where it came from."""

    model_config = _LETTER_MODEL_CONFIG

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

    model_config = _LETTER_MODEL_CONFIG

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

    model_config = _LETTER_MODEL_CONFIG

    placeholder: str = Field(examples=["[HETU_1]"])
    type: PiiType
    original: str


class SourceQuote(BaseModel):
    """The place in the letter that an extracted item comes from."""

    model_config = _LETTER_MODEL_CONFIG

    text: str = Field(
        description=(
            "The snippet of the redacted letter text that states the item, taken from the "
            "letter itself (not from the LLM's copy of it), with runs of whitespace "
            "collapsed to single spaces."
        ),
    )
    # Set by grounding.py, never by the LLM. Items that fail the check are moved to
    # LetterAnalysis.uncertainties instead of being returned, so in a response this is
    # always true; the field states the guarantee explicitly in the contract.
    verified: bool = Field(
        default=False,
        description="True when the backend found this snippet in the letter text.",
    )


class Deadline(BaseModel):
    """A date by which the recipient must do or pay something."""

    model_config = _LETTER_MODEL_CONFIG

    date: datetime.date = Field(
        description="Read from the letter text by the backend, not taken from the LLM.",
    )
    description: str
    source: SourceQuote


class Amount(BaseModel):
    """A sum of money the letter states."""

    model_config = _LETTER_MODEL_CONFIG

    # Decimal, never float: money must not pick up binary rounding errors. Read from the
    # letter text by the backend.
    value: Decimal
    currency: str = Field(default="EUR", description="ISO 4217 currency code.")
    description: str
    source: SourceQuote


class RequiredAction(BaseModel):
    """Something the recipient has to do."""

    model_config = _LETTER_MODEL_CONFIG

    action: str
    deadline_ref: int | None = Field(
        description="Index into LetterAnalysis.deadlines, or null if the action has none.",
    )
    source: SourceQuote


class LetterAnalysis(BaseModel):
    """What the letter says, in structured form. Every item has a verified source quote."""

    model_config = _LETTER_MODEL_CONFIG

    sender: str | None = Field(description="The sending organisation, if the letter names it.")
    letter_type: str | None = Field(description='For example "payment reminder".')
    summary: str = Field(description="A plain-language explanation in the output language.")
    deadlines: list[Deadline]
    amounts: list[Amount]
    reference_numbers: list[SourceQuote] = Field(
        description="Payment references (viitenumero) and case numbers, as written.",
    )
    required_actions: list[RequiredAction]
    uncertainties: list[str] = Field(
        description=(
            "What could not be determined. Includes every item the LLM extracted that "
            "could not be confirmed in the letter text."
        ),
    )


class AnalyzeLetterResponse(BaseModel):
    """The response of POST /letters/analyze."""

    model_config = _LETTER_MODEL_CONFIG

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
    analysis: LetterAnalysis | None = Field(
        description=(
            "The structured analysis. Null when no text was found, because there is "
            "nothing to analyse (see the no_text_found warning)."
        ),
    )
