"""Evaluates the chat: every question in questions.yaml, through the same code as POST /chat.

Costs one LLM call per question (more if an answer is regenerated), and one judge call per
answer that was given.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from app.chat.answerer import Search, answer_question
from app.config import Settings
from app.llm.provider import LlmProvider
from app.privacy.redactor import Redactor
from app.schemas.chat import (
    ChatAnswer,
    ChatLetter,
    ChatRequest,
    Citation,
    GuidanceCitation,
    LetterCitation,
)
from eval.judge import JudgedClaim, Judgement, judge_answer
from eval.measurement import Measurement, measure
from eval.questions import EvalQuestions, Question

INVALID_CITATIONS_MESSAGE = "Chat answer has invalid citations"


@dataclass(frozen=True)
class ChatTools:
    """Everything the chat needs besides the question."""

    search: Search
    llm: LlmProvider
    judge: LlmProvider
    redactor: Redactor
    licences: dict[str, str]
    settings: Settings
    # Letter name -> redacted text.
    letters: dict[str, str]


@dataclass(frozen=True)
class AskedQuestion:
    """What the chat did with one question."""

    question: Question
    # None if the request failed, as a user would have seen too.
    answer: ChatAnswer | None
    # None if there was no answer to judge, or the judge failed.
    judgement: Judgement | None
    request: Measurement = field(repr=False)

    @property
    def refused(self) -> bool:
        """The chat said that the sources do not answer the question."""
        return self.answer is not None and self.answer.refused

    @property
    def answered(self) -> bool:
        """The user got an answer."""
        return self.answer is not None and not self.answer.refused

    @property
    def wrote_invalid_citations(self) -> bool:
        """The first answer the LLM wrote had an invalid citation, or none at all."""
        return bool(self.request.logged(INVALID_CITATIONS_MESSAGE))

    @property
    def citations(self) -> list[Citation]:
        """The sources the answer cites; none if the request failed."""
        return self.answer.citations if self.answer else []

    @property
    def cites_expected_page(self) -> bool:
        """The answer cites a page that really answers the question."""
        return any(
            isinstance(citation, GuidanceCitation) and citation.url in self.question.sources
            for citation in self.citations
        )

    @property
    def cites_letter(self) -> bool:
        """The answer cites a line of the letter."""
        return any(isinstance(citation, LetterCitation) for citation in self.citations)

    @property
    def claims(self) -> list[JudgedClaim]:
        """The claims of the answer, as the judge saw them."""
        return self.judgement.claims if self.judgement else []


@dataclass(frozen=True)
class ChatResults:
    """What the chat did with every question, by where the answer is."""

    guidance: list[AskedQuestion]
    letter: list[AskedQuestion]
    refuse: list[AskedQuestion]

    def every_question(self) -> list[AskedQuestion]:
        """All questions, of every kind."""
        return [*self.guidance, *self.letter, *self.refuse]


def evaluate_chat(questions: EvalQuestions, tools: ChatTools) -> ChatResults:
    """Ask every question, each in a new conversation."""

    def ask_all(group: Sequence[Question]) -> list[AskedQuestion]:
        return [ask(question, tools) for question in group]

    return ChatResults(
        guidance=ask_all(questions.guidance),
        letter=ask_all(questions.letter),
        refuse=ask_all(questions.refuse),
    )


def ask(question: Question, tools: ChatTools) -> AskedQuestion:
    """Ask one question and have the answer judged.

    The letter's analysis is left out of the request: the chat uses it only to name the
    sender in a refusal, and each analysis would cost another LLM call.
    """
    letter_text = tools.letters[question.letter]
    answer: ChatAnswer | None = None
    with measure() as request:
        answer = answer_question(
            ChatRequest(
                letter=ChatLetter(redacted_text=letter_text, analysis=None),
                question=question.question,
                output_language=question.language,
            ),
            search=tools.search,
            llm=tools.llm,
            redactor=tools.redactor,
            licences=tools.licences,
            settings=tools.settings,
        )

    judgement: Judgement | None = None
    if answer is not None and not answer.refused:
        # Measured separately and thrown away: the judge is not part of what a user waits for.
        with measure():
            judgement = judge_answer(question.question, letter_text, answer, tools.judge)
    return AskedQuestion(question=question, answer=answer, judgement=judgement, request=request)
