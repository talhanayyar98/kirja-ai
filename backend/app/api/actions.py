"""POST /actions/ics and POST /actions/reply-draft: practical outputs from a letter's analysis.

HTTP layer only: it hands the request to actions/ics.py or actions/reply_draft.py and
maps their errors to status codes.
"""

import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response

from app.actions.ics import NoDeadlinesError, build_calendar
from app.actions.reply_draft import write_reply_draft
from app.api.dependencies import get_llm_provider, get_redactor
from app.config import Settings, get_settings
from app.llm.errors import LlmError
from app.llm.provider import LlmProvider
from app.privacy.redactor import Redactor
from app.schemas.actions import CalendarRequest, ReplyDraft, ReplyDraftRequest

router = APIRouter(prefix="/actions", tags=["actions"])

CALENDAR_MEDIA_TYPE = "text/calendar"
CALENDAR_FILE_NAME = "kirje-deadlines.ics"

# The calendar is a file, not JSON, so its 200 response is described by hand.
_CALENDAR_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "An iCalendar file (RFC 5545) with one all-day event per deadline.",
        "content": {CALENDAR_MEDIA_TYPE: {"schema": {"type": "string", "format": "binary"}}},
    },
    422: {"description": "The analysis has no verified deadline."},
}

_DRAFT_RESPONSES: dict[int | str, dict[str, str]] = {
    502: {
        "description": (
            "The AI service failed, or wrote a draft with numbers or placeholders that are "
            "not in the analysis, twice."
        )
    },
}


@router.post(
    "/ics",
    operation_id="downloadDeadlineCalendar",
    response_class=Response,
    responses=_CALENDAR_RESPONSES,
)
def download_calendar(
    request: CalendarRequest, settings: Annotated[Settings, Depends(get_settings)]
) -> Response:
    """Turn the analysis's verified deadlines into a .ics file, each with a reminder."""
    try:
        calendar = build_calendar(
            request.analysis,
            reminder_days_before=settings.ics_reminder_days_before,
            created_at=datetime.datetime.now(datetime.UTC),
        )
    except NoDeadlinesError as error:
        raise HTTPException(status_code=422, detail=error.user_message) from error
    return Response(
        content=calendar,
        media_type=f"{CALENDAR_MEDIA_TYPE}; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{CALENDAR_FILE_NAME}"'},
    )


# A plain `def`: redaction and the LLM call block, so FastAPI runs this in a worker thread.
@router.post("/reply-draft", operation_id="draftReply", responses=_DRAFT_RESPONSES)
def reply_draft(
    request: ReplyDraftRequest,
    llm: Annotated[LlmProvider, Depends(get_llm_provider)],
    redactor: Annotated[Redactor, Depends(get_redactor)],
) -> ReplyDraft:
    """Draft a reply or next-step checklist in Finnish and the user's language, to review."""
    try:
        return write_reply_draft(request, llm=llm, redactor=redactor)
    except LlmError as error:
        # 502 Bad Gateway, as for analysis and chat: the service this one depends on did
        # not give a usable answer.
        raise HTTPException(status_code=502, detail=error.user_message) from error
