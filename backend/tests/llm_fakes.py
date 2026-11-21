"""A fake LLM provider for tests: scripted answers, and a record of what it was sent.

It subclasses the real LlmProvider and replaces only _generate_json, the one method that
would call the network. Validation and the retry in complete_structured run as in
production.

build_app() builds the real app with this provider, a fake embedding model and a fake
knowledge-base search, so no test calls the LLM, loads the embedding model or needs
Postgres.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field

from fastapi import FastAPI
from pydantic import BaseModel

from app.api.dependencies import get_embedder, get_knowledge_search, get_llm_provider
from app.llm.provider import LlmProvider, Turn
from app.main import create_app
from tests.chat_fakes import FakeSearch
from tests.knowledge_fakes import FakeEmbedder

# Minimal valid answer for the LetterExtraction schema.
EMPTY_EXTRACTION: dict[str, object] = {
    "sender": None,
    "letter_type": None,
    "summary": "Fake summary for tests.",
    "deadlines": [],
    "amounts": [],
    "reference_numbers": [],
    "required_actions": [],
    "uncertainties": [],
}


@dataclass(frozen=True)
class RecordedCall:
    """What the provider was asked: the system prompt and the conversation."""

    system: str
    conversation: list[Turn]

    def all_text(self) -> str:
        """Everything that would have been sent to the provider, as one string."""
        return "\n".join([self.system, *(turn.text for turn in self.conversation)])


@dataclass
class FakeLlmProvider(LlmProvider):
    """Returns the scripted answers in order; repeats the last one when they run out.

    An answer is JSON text, or a callable that raises (to simulate a provider error).
    """

    answers: list[str | Callable[[], str]] = field(
        default_factory=lambda: [json.dumps(EMPTY_EXTRACTION)]
    )
    calls: list[RecordedCall] = field(default_factory=list)

    def _generate_json(self, system: str, conversation: list[Turn], schema: type[BaseModel]) -> str:
        self.calls.append(RecordedCall(system=system, conversation=list(conversation)))
        answer = self.answers[min(len(self.calls), len(self.answers)) - 1]
        if callable(answer):
            return answer()
        return answer


def extraction_json(**fields: object) -> str:
    """A LetterExtraction answer as JSON: EMPTY_EXTRACTION with `fields` replaced."""
    return json.dumps({**EMPTY_EXTRACTION, **fields})


def build_app(fake_llm: FakeLlmProvider, fake_search: FakeSearch | None = None) -> FastAPI:
    """A freshly built app with `fake_llm`, a fake embedder and `fake_search` (or none)."""
    search = fake_search if fake_search is not None else FakeSearch()
    app = create_app()
    app.dependency_overrides[get_llm_provider] = lambda: fake_llm
    app.dependency_overrides[get_embedder] = FakeEmbedder
    app.dependency_overrides[get_knowledge_search] = lambda: search
    return app
