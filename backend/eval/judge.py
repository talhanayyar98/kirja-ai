"""Scores the faithfulness of a chat answer with an LLM: do its sources support its claims?

The instructions are in judge_answer.md. The judge sees the letter, the guidance passages the
answer cites, the question and the answer, lists the answer's claims and marks each one as
supported or not. Faithfulness is the share of supported claims.

What the score cannot tell:

- The judge is an LLM and makes mistakes. Unless another model is chosen (--judge-model), it
  is also the model that wrote the answer, and may share its misunderstandings.
- It decides itself what counts as one claim, so the number of claims varies between runs.
- It does not check that each claim carries the right citation marker, only that some source
  supports it, nor whether the answer is complete or helpful.
- No human has rated the same answers, so how often the judge is right is unknown. The
  report lists every claim it rejected, so they can be checked by hand.
"""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from app.llm.provider import LlmProvider, Prompt
from app.schemas.chat import ChatAnswer, GuidanceCitation

PROMPT_FILE = Path(__file__).parent / "judge_answer.md"


class JudgedClaim(BaseModel):
    """One claim of an answer. The reason comes first, so the verdict follows from it."""

    model_config = ConfigDict(frozen=True)

    claim: str = Field(description="The claim, in English, in one short sentence.")
    reason: str = Field(description="What the sources say about it, in one short sentence.")
    supported: bool


class Judgement(BaseModel):
    """Every factual claim of one answer, judged."""

    model_config = ConfigDict(frozen=True)

    claims: list[JudgedClaim]


def judge_answer(
    question: str, letter_text: str, answer: ChatAnswer, judge: LlmProvider
) -> Judgement:
    """Ask `judge` which claims of `answer` its sources support."""
    passages = [
        f"{citation.heading_path}\n{citation.text}"
        for citation in answer.citations
        if isinstance(citation, GuidanceCitation)
    ]
    prompt = Prompt(
        system=PROMPT_FILE.read_text(encoding="utf-8"),
        user=(
            f"<letter>\n{letter_text}\n</letter>\n\n"
            f"<guidance>\n{'\n\n'.join(passages) or '(None cited.)'}\n</guidance>\n\n"
            f"<question>\n{question}\n</question>\n\n"
            f"<answer>\n{answer.answer}\n</answer>"
        ),
    )
    return judge.complete_structured(prompt, Judgement)
