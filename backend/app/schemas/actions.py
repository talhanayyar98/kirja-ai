"""Contracts of the actions: the .ics calendar file and the reply draft.

Both are built from the analysis that POST /letters/analyze returned, sent back by the
browser unchanged, as for the chat (ADR-029): the backend keeps nothing between requests.

The reply draft also has its own models for the LLM's raw answer (FinnishDraft and
TranslatedDraft). As in schemas/extraction.py, they are kept apart from the response:
the backend checks the raw answer (actions/draft_check.py) before it becomes a ReplyDraft.

Models that hold letter text or original values set hide_input_in_errors, so a
validation error cannot copy them into a log line.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.chat import MAX_LETTER_CHARS
from app.schemas.letter import LetterAnalysis, OutputLanguage, Redaction

_KEEP_VALUES_OUT_OF_ERRORS = ConfigDict(hide_input_in_errors=True)

# "reply": a short reply to the sender, for a letter that asks the recipient to answer,
# or to send information or documents. "checklist": the next steps, for any other letter.
DraftKind = Literal["reply", "checklist"]


class CalendarRequest(BaseModel):
    """The body of POST /actions/ics."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    analysis: LetterAnalysis = Field(
        description=(
            "analysis from POST /letters/analyze. Its text is written into the calendar "
            "file as it is sent, placeholders included."
        ),
    )


class DraftLetter(BaseModel):
    """The letter a draft is written for, as POST /letters/analyze returned it."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    redacted_text: str = Field(
        max_length=MAX_LETTER_CHARS,
        description=(
            "redacted_text from POST /letters/analyze, unchanged. Not sent to the AI "
            "service: it is only read so that new placeholders do not reuse the letter's "
            "numbers."
        ),
    )
    analysis: LetterAnalysis = Field(
        description="analysis from POST /letters/analyze, unchanged. The draft is built from it.",
    )


class ReplyDraftRequest(BaseModel):
    """The body of POST /actions/reply-draft."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    letter: DraftLetter
    output_language: OutputLanguage = Field(
        default="en",
        description=(
            "The user's language, as an ISO 639-1 code. The draft is always written in "
            "Finnish, and also in this language unless it is Finnish."
        ),
    )


class DraftText(BaseModel):
    """The draft in one language."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    title: str = Field(
        description=(
            "For a reply, the subject line of the message; for a checklist, a short heading."
        ),
    )
    body: str = Field(
        description=(
            "For a reply, the message from greeting to signature; for a checklist, one step "
            'per line, each line starting with "- ". Plain text. Parts the user must fill '
            "in are written in parentheses, such as (your name)."
        ),
    )


class FinnishDraft(BaseModel):
    """What the LLM must return when the user's language is Finnish. Never sent to the browser.

    A JSON schema (structured outputs), so the field descriptions are instructions to the
    model too. `kind` comes first so the model decides what to write before writing it.
    """

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    kind: DraftKind = Field(
        description=(
            '"reply" if the letter asks the recipient to answer the sender, or to send '
            'information or documents; "checklist" otherwise.'
        ),
    )
    finnish: DraftText = Field(description="The draft in Finnish.")


class TranslatedDraft(FinnishDraft):
    """What the LLM must return for any other language: the Finnish draft and a translation.

    A separate schema rather than a nullable field, so the model cannot leave the
    translation out when one is needed, and does not write one when none is.
    """

    translation: DraftText = Field(
        description="The same draft in the output language, with exactly the same content.",
    )


class ReplyDraft(BaseModel):
    """The response of POST /actions/reply-draft: a draft for the user to review."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    kind: DraftKind
    finnish: DraftText = Field(description="The draft in Finnish, the one to send or follow.")
    translation: DraftText | None = Field(
        description=(
            "The same draft in output_language, so the user can understand the Finnish one. "
            "Null when output_language is Finnish."
        ),
    )
    review_notice: str = Field(
        description=(
            "Written by the backend, in output_language: says the text is an AI draft to "
            "check against the letter before it is sent or acted on. The UI must show it."
        ),
    )
    redactions: list[Redaction] = Field(
        description=(
            "Placeholders created for this request, if the analysis sent back contained "
            "personal data, so the browser can show the real values. Never stored or logged."
        ),
    )
