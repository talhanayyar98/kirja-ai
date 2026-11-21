"""Chat contracts: the request and response of POST /chat, and the LLM's raw answer.

The chat is stateless (ADR-029): the browser sends the letter it got from
POST /letters/analyze, the conversation so far and the new question with every request,
and the backend keeps nothing between requests.

An answer cites its sources with markers: [L3] for line 3 of the letter, [2] for the
second knowledge-base passage the model was given. `citations` lists every source the
answer cites, and the backend has checked that each marker refers to a source it really
provided (chat/citation_check.py).

As in schemas/letter.py, models that hold letter text, questions or original values set
hide_input_in_errors, so a validation error cannot copy them into a log line.
"""

import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.letter import LetterAnalysis, OutputLanguage, Redaction

_KEEP_VALUES_OUT_OF_ERRORS = ConfigDict(hide_input_in_errors=True)

# Upper bounds that keep one request's size, and its prompt, reasonable. They are part of
# the API contract, not deployment settings. A ten-page letter is about 30 000 characters.
MAX_LETTER_CHARS = 100_000
MAX_QUESTION_CHARS = 2_000
MAX_MESSAGE_CHARS = 10_000
MAX_HISTORY_MESSAGES = 50

ChatRole = Literal["user", "assistant"]

# Why an answer was refused:
# - no_sources: there was no letter text and no knowledge-base passage was relevant
#   enough, so the LLM was not asked at all.
# - not_in_sources: the LLM said the sources it was given do not answer the question.
# - invalid_citations: the answer cited sources that were not provided (or none), and
#   so did the one regenerated answer.
RefusalReason = Literal["no_sources", "not_in_sources", "invalid_citations"]


class ChatMessage(BaseModel):
    """One earlier message of the conversation."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    role: ChatRole
    text: str = Field(
        min_length=1,
        max_length=MAX_MESSAGE_CHARS,
        description=(
            "What the user asked, or the answer text exactly as returned (placeholders "
            "included, not replaced by the original values)."
        ),
    )


class ChatLetter(BaseModel):
    """The letter the conversation is about, as POST /letters/analyze returned it."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    redacted_text: str = Field(
        max_length=MAX_LETTER_CHARS,
        description="redacted_text from POST /letters/analyze, unchanged.",
    )
    analysis: LetterAnalysis | None = Field(
        description="analysis from POST /letters/analyze, unchanged.",
    )


class ChatRequest(BaseModel):
    """The body of POST /chat."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    letter: ChatLetter
    history: list[ChatMessage] = Field(
        default_factory=list,
        max_length=MAX_HISTORY_MESSAGES,
        description=(
            "The conversation so far, oldest first. Only the most recent messages are "
            "used (CHAT_MAX_HISTORY_MESSAGES)."
        ),
    )
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    output_language: OutputLanguage = Field(
        default="en", description="Language of the answer, as an ISO 639-1 code."
    )


class LetterCitation(BaseModel):
    """A cited line of the user's letter."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    source_type: Literal["letter"] = "letter"
    id: str = Field(examples=["L3"], description="The marker used in the answer, without brackets.")
    line_number: int = Field(
        ge=1,
        description=(
            "The cited line, counting only the non-empty lines of the letter's "
            "redacted_text, from 1."
        ),
    )
    text: str = Field(description="The cited line, as the LLM saw it (redacted).")


class GuidanceCitation(BaseModel):
    """A cited passage of a public guidance page from the knowledge base."""

    source_type: Literal["knowledge_base"] = "knowledge_base"
    id: str = Field(examples=["2"], description="The marker used in the answer, without brackets.")
    url: str
    organisation: str
    title: str = Field(description="The page title.")
    heading_path: str = Field(
        description='Where the passage sits in the page, e.g. "Tax card > Applying".'
    )
    text: str = Field(description="The passage: an excerpt of the page, not the whole page.")
    licence: str | None = Field(
        description=(
            "The terms the page's text is used under, from sources.yaml. The UI must "
            "show it (InfoFinland's CC BY 4.0 requires attribution)."
        ),
    )
    fetched_at: datetime.datetime = Field(description="When the page was last fetched.")


Citation = Annotated[LetterCitation | GuidanceCitation, Field(discriminator="source_type")]


class ChatAnswer(BaseModel):
    """The response of POST /chat."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    answer: str = Field(
        description=(
            "The answer, with citation markers such as [L3] and [2]. When refused, a "
            "message written by the backend that says whom to ask instead."
        ),
    )
    citations: list[Citation] = Field(
        description="Every source the answer cites, in order of first citation."
    )
    refused: bool = Field(
        description="True when the sources did not support an answer, so none was given."
    )
    refusal_reason: RefusalReason | None
    redactions: list[Redaction] = Field(
        description=(
            "Placeholders created for this request (for personal data in the question or "
            "the conversation), so the browser can show the real values. Like the "
            "letter's mapping, never stored or logged."
        ),
    )


class ModelAnswer(BaseModel):
    """What the LLM must return for a question. Never sent to the browser.

    A JSON schema (structured outputs), so the field descriptions are instructions to
    the model too. answer_found comes first so the model commits to whether the sources
    answer the question before it writes anything.
    """

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    answer_found: bool = Field(
        description=(
            "true if the letter and the guidance passages answer the question, at least "
            "in part; false if they do not."
        )
    )
    answer: str = Field(
        description=(
            "The answer in the output language, with a citation marker after every "
            "claim. An empty string when answer_found is false."
        )
    )
