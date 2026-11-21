"""The letter analysis pipeline, step by step: intake, redaction, structured extraction,
then grounding.

This is the one place that fixes the order of the steps. The order is the privacy
guarantee: text is redacted here, and only the redacted text is passed to the extraction
step, which is the first step that sends anything off the server.
"""

import logging

from app.config import Settings
from app.extraction.extractor import extract_letter
from app.extraction.grounding import ground_extraction
from app.intake.text_extraction import extract_text
from app.llm.provider import LlmProvider
from app.privacy.redactor import Redactor
from app.schemas.letter import AnalyzeLetterResponse, LetterAnalysis, OutputLanguage, PageText

logger = logging.getLogger(__name__)


def analyze_letter(
    data: bytes,
    *,
    settings: Settings,
    redactor: Redactor,
    llm: LlmProvider,
    output_language: OutputLanguage,
) -> AnalyzeLetterResponse:
    """Extract the letter's text, redact personal data, then extract and verify its facts."""
    extracted = extract_text(
        data,
        max_upload_bytes=settings.max_upload_bytes,
        max_pdf_pages=settings.max_pdf_pages,
        ocr_timeout_seconds=settings.ocr_timeout_seconds,
        low_confidence_threshold=settings.ocr_low_confidence_threshold,
    )

    redacted = redactor.redact_pages([page.text for page in extracted.pages])
    redacted_pages = [
        _with_text(page, text) for page, text in zip(extracted.pages, redacted.pages, strict=True)
    ]
    counts = redacted.counts()
    # Counts only: the mapping holds the personal data itself and is never logged.
    logger.info("Letter redacted", extra={"redaction_counts": counts})
    redacted_text = "\n\n".join(page.text for page in redacted_pages if page.text)

    return AnalyzeLetterResponse(
        redacted_text=redacted_text,
        pages=redacted_pages,
        ocr_confidence=extracted.ocr_confidence,
        warnings=extracted.warnings,
        redactions=redacted.redactions,
        redaction_counts=counts,
        analysis=_analyse(redacted_text, settings, llm, output_language),
    )


def _analyse(
    redacted_text: str, settings: Settings, llm: LlmProvider, output_language: OutputLanguage
) -> LetterAnalysis | None:
    """Extract facts from the redacted text and keep the ones the letter confirms.

    Returns None for a letter with no text: there is nothing to analyse, the LLM call
    would cost money for nothing, and the no_text_found warning already tells the user.
    """
    if not redacted_text.strip():
        return None
    extraction = extract_letter(redacted_text, output_language, llm)
    return ground_extraction(extraction, redacted_text, settings.grounding_min_similarity)


def _with_text(page: PageText, text: str) -> PageText:
    """A copy of `page` with its text replaced by the redacted text."""
    return page.model_copy(update={"text": text})
