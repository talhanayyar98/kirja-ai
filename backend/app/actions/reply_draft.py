"""Drafts a short reply or next-step checklist from a letter's analysis, for the user to review.

The draft is written in Finnish, the language the sender reads, and also in the user's
language so they can understand what they would send. The steps, in order (ADR-034):

1. Redact. Every text field of the analysis goes through the redactor again, because it
   comes from the browser (the same reasoning as ADR-032). The letter's redacted text is
   part of the same redaction call only so that a new placeholder is numbered after the
   letter's own ones; it is not sent to the LLM. The draft is built from the analysis
   alone, as the spec asks.
2. Ask the LLM for a draft. The schema has a translation only when the user's language
   is not Finnish.
3. Check in code that every number and placeholder in the draft is in the analysis
   (draft_check.py). On a problem, regenerate once with the problems listed; a second
   failure is an error, because a draft with an invented reference number is worse than
   no draft.
4. Mark it. The response carries the backend's own notice that this is an AI draft to
   check (review_notices.py), never the model's words.

Logs hold counts and the draft's kind only, never text.
"""

import logging

from app.actions.analysis_texts import all_texts, map_texts
from app.actions.draft_check import check_draft
from app.actions.review_notices import REVIEW_NOTICES
from app.extraction.extractor import LANGUAGE_NAMES
from app.llm.errors import InvalidLlmOutputError
from app.llm.prompt_files import load_prompt, render_prompt
from app.llm.provider import LlmProvider, Prompt
from app.privacy.redactor import Redactor
from app.schemas.actions import (
    DraftLetter,
    FinnishDraft,
    ReplyDraft,
    ReplyDraftRequest,
    TranslatedDraft,
)
from app.schemas.letter import LetterAnalysis, OutputLanguage, Redaction

logger = logging.getLogger(__name__)

DRAFT_PROMPT_FILE = "write_reply_draft.md"
DRAFT_CORRECTION_PROMPT_FILE = "correct_reply_draft.md"

# The first draft and one regeneration, as for the chat's citations (ADR-031).
DRAFT_ATTEMPTS = 2


def write_reply_draft(
    request: ReplyDraftRequest, *, llm: LlmProvider, redactor: Redactor
) -> ReplyDraft:
    """A reply or checklist for the letter, in Finnish and the user's language."""
    analysis, redactions = redact_analysis(request.letter, redactor)
    prompt = Prompt(
        system=load_prompt(DRAFT_PROMPT_FILE),
        user=build_user_message(analysis, request.output_language),
    )
    schema = FinnishDraft if request.output_language == "fi" else TranslatedDraft
    draft = _draft_with_known_numbers(prompt, schema, analysis, llm)
    return ReplyDraft(
        kind=draft.kind,
        finnish=draft.finnish,
        translation=draft.translation if isinstance(draft, TranslatedDraft) else None,
        review_notice=REVIEW_NOTICES[request.output_language],
        redactions=redactions,
    )


def redact_analysis(
    letter: DraftLetter, redactor: Redactor
) -> tuple[LetterAnalysis, list[Redaction]]:
    """The analysis with every text field redacted again, and the placeholders created."""
    texts = all_texts(letter.analysis)
    redacted = redactor.redact_pages([letter.redacted_text, *texts])
    _letter_text, *redacted_texts = redacted.pages
    # The same text always redacts to the same result, so a text that occurs twice
    # (two actions quoting one sentence) maps to one value here.
    redacted_by_original = dict(zip(texts, redacted_texts, strict=True))
    # Counts only, as everywhere: the mapping holds the personal data itself.
    logger.info("Reply draft input redacted", extra={"redaction_counts": redacted.counts()})
    return map_texts(letter.analysis, redacted_by_original.__getitem__), redacted.redactions


def build_user_message(analysis: LetterAnalysis, output_language: OutputLanguage) -> str:
    """The request: the output language and the redacted analysis as JSON, each tagged.

    JSON because the analysis already has a precise shape; the system prompt explains
    its fields. Everything that varies goes here, so the system prompt never changes.
    """
    return (
        f"<output_language>{LANGUAGE_NAMES[output_language]}</output_language>\n\n"
        f"<analysis>\n{analysis.model_dump_json(indent=2)}\n</analysis>"
    )


def draft_texts(draft: FinnishDraft) -> list[str]:
    """Every text the model wrote: the Finnish draft and, if there is one, the translation."""
    versions = [draft.finnish]
    if isinstance(draft, TranslatedDraft):
        versions.append(draft.translation)
    return [text for version in versions for text in (version.title, version.body)]


def _draft_with_known_numbers(
    prompt: Prompt, schema: type[FinnishDraft], analysis: LetterAnalysis, llm: LlmProvider
) -> FinnishDraft:
    """Ask for a draft; regenerate once if it has numbers or placeholders not in the analysis."""
    attempt_prompt = prompt
    for attempt in range(1, DRAFT_ATTEMPTS + 1):
        draft = llm.complete_structured(attempt_prompt, schema)
        check = check_draft(draft_texts(draft), analysis)
        if check.is_valid:
            logger.info(
                "Reply draft written", extra={"draft_kind": draft.kind, "llm_attempts": attempt}
            )
            return draft
        # Counts only: the problems quote numbers from the draft.
        logger.warning(
            "Reply draft has details that are not in the analysis",
            extra={
                "attempt": attempt,
                "unknown_numbers": len(check.unknown_numbers),
                "unknown_placeholders": len(check.unknown_placeholders),
            },
        )
        attempt_prompt = _with_problems(prompt, check.problems())
    raise InvalidLlmOutputError(
        "The AI service wrote a draft with details that are not in your letter. Try again."
    )


def _with_problems(prompt: Prompt, problems: list[str]) -> Prompt:
    """The original prompt plus a note on what was wrong with the previous draft.

    The previous draft itself is not shown, as for the chat's citations: the model
    writes again from the same analysis, and only needs to know what to avoid.
    """
    correction = render_prompt(
        DRAFT_CORRECTION_PROMPT_FILE, problems="\n".join(f"- {problem}" for problem in problems)
    )
    return Prompt(system=prompt.system, user=f"{prompt.user}\n\n{correction}")
