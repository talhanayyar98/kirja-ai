"""Answers a question about a letter, citing the letter's lines and public guidance.

The steps, in order, and where each decision is made (ADR-029 to ADR-032):

1. Redact. The letter text, the conversation and the question all go through the
   redactor again, because they come from the browser and the server does not take it
   on trust that they are redacted. The letter text the browser sends is the server's
   own redacted output, so for it this changes nothing (measured on all fixtures); the
   question and the conversation are what the user typed.
2. Retrieve. Hybrid search with the redacted question, preceded by the user's previous
   message if there is one (search_query). Only chunks that pass the relevance gate
   (retrieval.hybrid.relevant_hits) are kept, at most CHAT_MAX_GUIDANCE_CHUNKS of them. A
   chunk below the threshold never reaches the LLM.
3. Refuse in code, without asking the LLM, if there is nothing to answer from: no letter
   text and no relevant chunk.
4. Ask the LLM, which must say whether the sources answer the question. If they do not,
   refuse.
5. Check the citations in code (citation_check.py). On any problem, regenerate once with
   the problems listed; if the second answer fails too, refuse.

A refusal always carries the backend's own message (refusals.py), never the model's
text. Logs hold counts, similarities and source IDs only, never text.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass

from app.chat.citation_check import check_citations, remove_citation_markers
from app.chat.refusals import refusal_message
from app.chat.sources import ChatSources
from app.config import Settings
from app.extraction.extractor import LANGUAGE_NAMES
from app.llm.prompt_files import load_prompt, render_prompt
from app.llm.provider import LlmProvider, Prompt
from app.privacy.redactor import Redactor
from app.retrieval.hybrid import HybridHit, relevant_hits
from app.schemas.chat import ChatAnswer, ChatMessage, ChatRequest, ModelAnswer, RefusalReason
from app.schemas.letter import OutputLanguage, Redaction

logger = logging.getLogger(__name__)

ANSWER_PROMPT_FILE = "answer_question.md"
CITATION_CORRECTION_PROMPT_FILE = "correct_citations.md"

# The first answer and one regeneration, as the spec asks. A third try would mostly cost
# money: an answer that cannot cite its sources twice in a row is better refused.
CITATION_ATTEMPTS = 2

# Search(question) -> fused candidates, best first. A parameter rather than a database
# call here, so the answerer can be tested without Postgres and the embedding model.
Search = Callable[[str], list[HybridHit]]


@dataclass(frozen=True)
class RedactedChat:
    """The request's texts after redaction, plus the placeholders this request created."""

    letter_text: str
    history: list[ChatMessage]
    question: str
    redactions: list[Redaction]


@dataclass(frozen=True)
class _Answered:
    """An answer whose citations passed the check."""

    text: str
    cited_ids: tuple[str, ...]
    attempts: int


@dataclass(frozen=True)
class _Refused:
    """The LLM's attempts ended without a usable answer."""

    reason: RefusalReason
    attempts: int


def answer_question(
    request: ChatRequest,
    *,
    search: Search,
    llm: LlmProvider,
    redactor: Redactor,
    licences: dict[str, str],
    settings: Settings,
) -> ChatAnswer:
    """Answer `request.question` from the letter and the relevant guidance, or refuse."""
    redacted = redact_chat(request, redactor, settings.chat_max_history_messages)
    candidates = search(search_query(redacted.history, redacted.question))
    guidance = relevant_hits(candidates, settings.retrieval_min_similarity)
    sources = ChatSources.build(
        redacted.letter_text, guidance[: settings.chat_max_guidance_chunks], licences
    )
    _log_sources(candidates, sources, redacted)

    if sources.is_empty:
        return _refusal("no_sources", request, redacted, attempts=0)

    prompt = Prompt(
        system=load_prompt(ANSWER_PROMPT_FILE),
        user=build_user_message(
            sources, redacted.history, redacted.question, request.output_language
        ),
    )
    outcome = _answer_with_valid_citations(prompt, sources, llm)
    if isinstance(outcome, _Refused):
        return _refusal(outcome.reason, request, redacted, outcome.attempts)

    answer = ChatAnswer(
        answer=outcome.text,
        citations=sources.citations(outcome.cited_ids),
        refused=False,
        refusal_reason=None,
        redactions=redacted.redactions,
    )
    _log_answer(answer, outcome.attempts)
    return answer


def redact_chat(request: ChatRequest, redactor: Redactor, max_history: int) -> RedactedChat:
    """Redact the letter, the most recent `max_history` messages and the question together.

    One redaction call over all of them, so a value that appears in several gets one
    placeholder, and new placeholders are numbered after those already in the letter.
    """
    history = request.history[-max_history:] if max_history > 0 else []
    texts = [request.letter.redacted_text, *(message.text for message in history), request.question]
    redacted = redactor.redact_pages(texts)
    letter_text, *history_texts, question = redacted.pages
    # Counts only, as in pipeline.py: the mapping holds the personal data itself.
    logger.info("Chat redacted", extra={"redaction_counts": redacted.counts()})
    return RedactedChat(
        letter_text=letter_text,
        history=[
            ChatMessage(role=message.role, text=text)
            for message, text in zip(history, history_texts, strict=True)
        ],
        question=question,
        redactions=redacted.redactions,
    )


def search_query(history: list[ChatMessage], question: str) -> str:
    """What the knowledge base is searched with: the question, after the user's previous
    message if there is one.

    A follow-up such as "What if I miss one of them?" names nothing to search for; the
    question before it does. Only the user's own previous message is added, not the
    answers, which would pull the search towards whatever was cited last. ADR-030 has the
    measurement.
    """
    previous_questions = [message.text for message in history if message.role == "user"]
    if not previous_questions:
        return question
    return f"{previous_questions[-1]}\n{question}"


def build_user_message(
    sources: ChatSources,
    history: list[ChatMessage],
    question: str,
    output_language: OutputLanguage,
) -> str:
    """The request: language, numbered sources, conversation and question, each tagged.

    Everything that varies per request goes here, so the system prompt is the same on
    every call. The tags let the system prompt say exactly which text is data.
    """
    return (
        f"<output_language>{LANGUAGE_NAMES[output_language]}</output_language>\n\n"
        f"<letter>\n{sources.letter_prompt_block()}\n</letter>\n\n"
        f"<guidance>\n{sources.guidance_prompt_block()}\n</guidance>\n\n"
        f"<conversation>\n{_conversation_block(history)}\n</conversation>\n\n"
        f"<question>\n{question}\n</question>"
    )


def _conversation_block(history: list[ChatMessage]) -> str:
    """Earlier messages, oldest first, without their citation markers."""
    if not history:
        return "(No earlier messages.)"
    return "\n".join(
        f'<message role="{message.role}">{remove_citation_markers(message.text)}</message>'
        for message in history
    )


def _answer_with_valid_citations(
    prompt: Prompt, sources: ChatSources, llm: LlmProvider
) -> _Answered | _Refused:
    """Ask for an answer; regenerate once if its citations fail the check."""
    attempt_prompt = prompt
    for attempt in range(1, CITATION_ATTEMPTS + 1):
        model_answer = llm.complete_structured(attempt_prompt, ModelAnswer)
        if not model_answer.answer_found:
            return _Refused(reason="not_in_sources", attempts=attempt)
        check = check_citations(model_answer.answer, sources.ids)
        if check.is_valid:
            return _Answered(text=model_answer.answer, cited_ids=check.cited_ids, attempts=attempt)
        logger.warning(
            "Chat answer has invalid citations",
            extra={"attempt": attempt, "citation_problems": list(check.problems)},
        )
        attempt_prompt = _with_citation_problems(prompt, check.problems, sources)
    return _Refused(reason="invalid_citations", attempts=CITATION_ATTEMPTS)


def _with_citation_problems(
    prompt: Prompt, problems: tuple[str, ...], sources: ChatSources
) -> Prompt:
    """The original prompt plus a note on what was wrong with the previous answer.

    The previous answer itself is not shown: the model answers again from the same
    sources, and only needs to know which citations to avoid.
    """
    correction = render_prompt(
        CITATION_CORRECTION_PROMPT_FILE,
        problems="\n".join(f"- {problem}" for problem in problems),
        valid_ids=", ".join(f"[{source_id}]" for source_id in _sorted_ids(sources.ids)),
    )
    return Prompt(system=prompt.system, user=f"{prompt.user}\n\n{correction}")


def _sorted_ids(ids: frozenset[str]) -> list[str]:
    """Letter lines first (L1, L2, ... L10), then guidance (1, 2, ...), in number order."""
    return sorted(ids, key=lambda source_id: (source_id[0] != "L", int(source_id.lstrip("L"))))


def _refusal(
    reason: RefusalReason, request: ChatRequest, redacted: RedactedChat, attempts: int
) -> ChatAnswer:
    """A refused answer, with the backend's message in the output language."""
    sender = request.letter.analysis.sender if request.letter.analysis is not None else None
    logger.info("Chat refused", extra={"refusal_reason": reason, "llm_attempts": attempts})
    return ChatAnswer(
        answer=refusal_message(request.output_language, sender),
        citations=[],
        refused=True,
        refusal_reason=reason,
        redactions=redacted.redactions,
    )


def _log_sources(candidates: list[HybridHit], sources: ChatSources, redacted: RedactedChat) -> None:
    """How much the answer has to go on. Numbers only."""
    similarities = [
        hit.vector_similarity for hit in candidates if hit.vector_similarity is not None
    ]
    logger.info(
        "Chat sources ready",
        extra={
            "candidate_chunks": len(candidates),
            "top_similarity": round(max(similarities), 4) if similarities else None,
            "guidance_chunks": len(sources.guidance),
            "guidance_similarities": [
                round(hit.vector_similarity or 0.0, 4) for hit in sources.guidance
            ],
            "letter_lines": len(sources.letter_lines),
            "history_messages": len(redacted.history),
        },
    )


def _log_answer(answer: ChatAnswer, attempts: int) -> None:
    """What was cited, by kind. Numbers only."""
    letter_citations = sum(1 for citation in answer.citations if citation.source_type == "letter")
    logger.info(
        "Chat answered",
        extra={
            "llm_attempts": attempts,
            "cited_letter_lines": letter_citations,
            "cited_guidance_chunks": len(answer.citations) - letter_citations,
        },
    )
