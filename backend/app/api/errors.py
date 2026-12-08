"""Turning service errors into HTTP errors, the same way in every router."""

from fastapi import HTTPException

from app.llm.errors import LlmError


def ai_service_failed(error: LlmError) -> HTTPException:
    """502 Bad Gateway, with the error's message for the user.

    This server worked and the user's input was fine, but the AI service it depends on
    did not give a usable answer. Used for letter analysis, the chat and reply drafts.
    """
    return HTTPException(status_code=502, detail=error.user_message)
