"""The letter analysis pipeline, step by step: intake, then redaction (then, in Phase 3,
structured extraction and grounding).

This is the one place that fixes the order of the steps. The order is the privacy
guarantee: text is redacted here, before any later step can send it off the server.
"""

import logging

from app.config import Settings
from app.intake.text_extraction import extract_text
from app.privacy.redactor import Redactor
from app.schemas.letter import AnalyzeLetterResponse, PageText

logger = logging.getLogger(__name__)


def analyze_letter(data: bytes, settings: Settings, redactor: Redactor) -> AnalyzeLetterResponse:
    """Extract the letter's text, then redact personal data from it."""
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

    return AnalyzeLetterResponse(
        redacted_text="\n\n".join(page.text for page in redacted_pages if page.text),
        pages=redacted_pages,
        ocr_confidence=extracted.ocr_confidence,
        warnings=extracted.warnings,
        redactions=redacted.redactions,
        redaction_counts=counts,
    )


def _with_text(page: PageText, text: str) -> PageText:
    """A copy of `page` with its text replaced by the redacted text."""
    return page.model_copy(update={"text": text})
