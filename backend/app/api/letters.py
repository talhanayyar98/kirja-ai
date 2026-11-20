"""POST /letters/analyze: accepts an uploaded letter and returns its analysis.

Phase 1 returns only the extracted text and its OCR confidence; redaction (Phase 2) and
structured extraction (Phase 3) are added to the same endpoint later.

HTTP layer only: it reads the upload, calls the intake service, and maps intake errors
to status codes.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.config import Settings, get_settings
from app.intake.errors import (
    FileTooLargeError,
    IntakeError,
    OcrTimeoutError,
    TooManyPagesError,
    UnreadableFileError,
    UnsupportedFileTypeError,
)
from app.intake.text_extraction import extract_text
from app.schemas.letter import ExtractedText

router = APIRouter(prefix="/letters", tags=["letters"])

_STATUS_BY_ERROR: dict[type[IntakeError], int] = {
    FileTooLargeError: 413,
    UnsupportedFileTypeError: 415,
    UnreadableFileError: 422,
    TooManyPagesError: 422,
    OcrTimeoutError: 422,
}

_ERROR_RESPONSES: dict[int | str, dict[str, str]] = {
    413: {"description": "The file is larger than the configured limit."},
    415: {"description": "The file is not a PDF, PNG or JPEG (judged by its content)."},
    422: {"description": "The file could not be read, has too many pages, or OCR timed out."},
}


# A plain `def`: OCR is CPU-bound and blocking, so FastAPI runs this in a worker thread
# instead of on the event loop.
@router.post("/analyze", operation_id="analyzeLetter", responses=_ERROR_RESPONSES)
def analyze_letter(
    file: Annotated[UploadFile, File(description="A photo or PDF of the letter.")],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ExtractedText:
    """Extract the text of an uploaded letter (PDF, PNG or JPEG)."""
    # Read at most one byte past the limit: enough to tell the file is too large without
    # reading all of it. FastAPI closes the upload after the response is sent (verified
    # in fastapi/routing.py), so the bytes live only in this request's memory.
    data = file.file.read(settings.max_upload_bytes + 1)
    try:
        return extract_text(
            data,
            max_upload_bytes=settings.max_upload_bytes,
            max_pdf_pages=settings.max_pdf_pages,
            ocr_timeout_seconds=settings.ocr_timeout_seconds,
            low_confidence_threshold=settings.ocr_low_confidence_threshold,
        )
    except IntakeError as error:
        raise HTTPException(status_code=_status_for(error), detail=error.user_message) from error


def _status_for(error: IntakeError) -> int:
    """The HTTP status for an intake error; 422 for any subclass not listed."""
    for error_type, status_code in _STATUS_BY_ERROR.items():
        if isinstance(error, error_type):
            return status_code
    return 422
