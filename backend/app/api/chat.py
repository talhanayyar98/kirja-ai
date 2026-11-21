"""POST /chat: answers a question about a letter, citing the letter and public guidance.

HTTP layer only: it hands the request to chat/answerer.py with the services it needs,
and maps database and LLM failures to status codes. A refusal is not an error: it is a
normal 200 response with refused set to true.
"""

import logging
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import (
    get_knowledge_search,
    get_llm_provider,
    get_redactor,
    get_source_licences,
)
from app.chat.answerer import Search, answer_question
from app.config import Settings, get_settings
from app.llm.errors import LlmError
from app.llm.provider import LlmProvider
from app.privacy.redactor import Redactor
from app.schemas.chat import ChatAnswer, ChatRequest

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])

_ERROR_RESPONSES: dict[int | str, dict[str, str]] = {
    502: {"description": "The AI service failed or returned an unusable answer."},
    503: {"description": "The knowledge base could not be searched."},
}


# A plain `def`: embedding the question, the database query and the LLM call all block,
# so FastAPI runs this in a worker thread instead of on the event loop.
@router.post("/chat", operation_id="askAboutLetter", responses=_ERROR_RESPONSES)
def chat(
    request: ChatRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    search: Annotated[Search, Depends(get_knowledge_search)],
    llm: Annotated[LlmProvider, Depends(get_llm_provider)],
    redactor: Annotated[Redactor, Depends(get_redactor)],
    licences: Annotated[dict[str, str], Depends(get_source_licences)],
) -> ChatAnswer:
    """Answer a question from the letter and the knowledge base, with citations, or refuse."""
    try:
        return answer_question(
            request,
            search=search,
            llm=llm,
            redactor=redactor,
            licences=licences,
            settings=settings,
        )
    except psycopg.Error as error:
        # The class and SQLSTATE only: a server error message can quote a query
        # parameter, and here one parameter is the (redacted) question. Whether the
        # database is reachable at all is reported by GET /health.
        logger.error(
            "Knowledge base search failed",
            extra={"error_type": type(error).__name__, "sqlstate": error.sqlstate},
        )
        raise HTTPException(
            status_code=503,
            detail="The guidance database is not available right now. Try again later.",
        ) from error
    except LlmError as error:
        # 502 Bad Gateway, as for letter analysis: the service this one depends on
        # did not give a usable answer.
        raise HTTPException(status_code=502, detail=error.user_message) from error
