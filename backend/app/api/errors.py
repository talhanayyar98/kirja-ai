"""Turning errors into HTTP error responses, the same way in every router and middleware."""

from fastapi import HTTPException
from starlette.responses import JSONResponse

from app.llm.errors import LlmError


def ai_service_failed(error: LlmError) -> HTTPException:
    """502 Bad Gateway, with the error's message for the user.

    This server worked and the user's input was fine, but the AI service it depends on
    did not give a usable answer. Used for letter analysis, the chat and reply drafts.
    """
    return HTTPException(status_code=502, detail=error.user_message)


def error_response(
    status_code: int, message: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    """An error in the {"detail": ...} shape FastAPI uses for its own errors.

    For the middlewares: they answer before a router's HTTPException could be handled.
    """
    return JSONResponse({"detail": message}, status_code=status_code, headers=headers)
