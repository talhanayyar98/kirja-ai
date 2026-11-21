"""POST /letters/analyze: accepts an uploaded letter and returns its analysis.

The response has the redacted text, the OCR confidence, the placeholder mapping and the
structured, verified analysis.

HTTP layer only: it reads the upload, calls the pipeline, and maps intake and LLM errors
to status codes.
"""

from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app import pipeline
from app.config import Settings, get_settings
from app.intake.errors import (
    FileTooLargeError,
    IntakeError,
    OcrTimeoutError,
    TooManyPagesError,
    UnreadableFileError,
    UnsupportedFileTypeError,
)
from app.llm.anthropic_provider import AnthropicProvider
from app.llm.errors import LlmError
from app.llm.provider import LlmProvider
from app.privacy.redactor import Redactor
from app.schemas.letter import AnalyzeLetterResponse, OutputLanguage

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
    502: {"description": "The AI service failed or returned an unusable analysis."},
}


@lru_cache
def get_redactor() -> Redactor:
    """The process-wide redactor. Cached because loading the spaCy model takes seconds.

    A dependency, so tests can swap in a redactor with a fake name detector.
    """
    return Redactor.with_spacy_names()


@lru_cache
def get_llm_provider() -> LlmProvider:
    """The process-wide LLM provider. Cached so every request shares one HTTP client.

    A dependency, so tests can swap in a fake provider and never call the real API.
    """
    return AnthropicProvider.from_settings(get_settings())


# A plain `def`: OCR is CPU-bound and blocking, so FastAPI runs this in a worker thread
# instead of on the event loop.
@router.post("/analyze", operation_id="analyzeLetter", responses=_ERROR_RESPONSES)
def analyze_letter(
    file: Annotated[UploadFile, File(description="A photo or PDF of the letter.")],
    settings: Annotated[Settings, Depends(get_settings)],
    redactor: Annotated[Redactor, Depends(get_redactor)],
    llm: Annotated[LlmProvider, Depends(get_llm_provider)],
    output_language: Annotated[
        OutputLanguage,
        Form(description="Language of the explanation, as an ISO 639-1 code."),
    ] = "en",
) -> AnalyzeLetterResponse:
    """Read an uploaded letter (PDF, PNG or JPEG), redact personal data, and analyse it."""
    # Read at most one byte past the limit: enough to tell the file is too large without
    # reading all of it. FastAPI closes the upload after the response is sent (verified
    # in fastapi/routing.py), so the bytes live only in this request's memory.
    data = file.file.read(settings.max_upload_bytes + 1)
    try:
        return pipeline.analyze_letter(
            data,
            settings=settings,
            redactor=redactor,
            llm=llm,
            output_language=output_language,
        )
    except IntakeError as error:
        raise HTTPException(status_code=_status_for(error), detail=error.user_message) from error
    except LlmError as error:
        # 502 Bad Gateway: this server worked, but the service it depends on did not
        # give a usable answer. The user's file was fine.
        raise HTTPException(status_code=502, detail=error.user_message) from error


def _status_for(error: IntakeError) -> int:
    """The HTTP status for an intake error; 422 for any subclass not listed."""
    for error_type, status_code in _STATUS_BY_ERROR.items():
        if isinstance(error, error_type):
            return status_code
    return 422
