"""The evaluation questions in eval/questions.yaml, as typed values."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

QUESTIONS_FILE = Path(__file__).parent / "questions.yaml"


class Question(BaseModel):
    """A question asked with a fictional letter open."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    question: str
    language: Literal["en", "fi"]
    letter: str


class GuidanceQuestion(Question):
    """A question the knowledge base answers, with every page that answers it."""

    sources: tuple[str, ...] = Field(min_length=1)


class EvalQuestions(BaseModel):
    """All questions, by what the chat should do with them."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    guidance: tuple[GuidanceQuestion, ...]
    letter: tuple[Question, ...]
    refuse: tuple[Question, ...]


def load_questions() -> EvalQuestions:
    """Read and validate eval/questions.yaml."""
    return EvalQuestions.model_validate(yaml.safe_load(QUESTIONS_FILE.read_text(encoding="utf-8")))
