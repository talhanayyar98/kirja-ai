"""The evaluation questions in eval/questions.yaml, as typed values."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

QUESTIONS_FILE = Path(__file__).parent / "questions.yaml"


class Question(BaseModel):
    """A question asked with a fictional letter open."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    question: str
    language: Literal["en", "fi"]
    letter: str
    # Every page that answers it. Only guidance questions have any.
    sources: tuple[str, ...] = ()


class EvalQuestions(BaseModel):
    """All questions, by where the answer is."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    guidance: tuple[Question, ...]
    letter: tuple[Question, ...]
    refuse: tuple[Question, ...]


def load_questions() -> EvalQuestions:
    """Read and validate eval/questions.yaml."""
    return EvalQuestions.model_validate(yaml.safe_load(QUESTIONS_FILE.read_text(encoding="utf-8")))
