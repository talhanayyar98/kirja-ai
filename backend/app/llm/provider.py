"""The LLM interface the rest of the backend uses, independent of any one provider.

complete_structured(prompt, schema) returns a validated Pydantic model. It owns the part
that is the same for every provider: validating the answer against the schema, and on a
validation failure asking the model once more, with the error message. A provider
implementation only has to turn a conversation into JSON text (_generate_json).

Letter extraction and the chat both use complete_structured: the chat's answer is a
small schema too (whether the sources answer the question, and the answer). A plain-text
complete() will be added only when something needs it.
"""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ValidationError
from pydantic_core import ErrorDetails

from app.llm.errors import InvalidLlmOutputError
from app.llm.prompt_files import bullet_list, render_prompt

logger = logging.getLogger(__name__)

CORRECTION_PROMPT_FILE = "correct_invalid_output.md"


@dataclass(frozen=True)
class Prompt:
    """Instructions (system) and the request itself (user)."""

    system: str
    user: str

    def with_note(self, note: str) -> "Prompt":
        """The same prompt with `note` added after the request, as a paragraph of its own."""
        return Prompt(system=self.system, user=f"{self.user}\n\n{note}")


@dataclass(frozen=True)
class Turn:
    """One message of a conversation with the model."""

    role: Literal["user", "assistant"]
    text: str


class LlmProvider(ABC):
    """An LLM that can answer in a given JSON schema."""

    def complete_structured[ModelT: BaseModel](
        self, prompt: Prompt, schema: type[ModelT]
    ) -> ModelT:
        """Ask the model for an answer matching `schema`, and validate it.

        Structured outputs make the provider follow the JSON schema, but some rules
        cannot be written as a JSON schema (number ranges, patterns, rules that link two
        fields). Pydantic checks those. If the answer fails, the model gets the error
        messages and one more attempt; a second failure is an error, not a guess.
        """
        conversation = [Turn(role="user", text=prompt.user)]
        first_answer = self._generate_json(prompt.system, conversation, schema)
        try:
            return schema.model_validate_json(first_answer)
        except ValidationError as error:
            _log_validation_failure("LLM answer failed validation; asking once more", error)
            correction = _correction_request(error)

        retry_conversation = [
            *conversation,
            Turn(role="assistant", text=first_answer),
            Turn(role="user", text=correction),
        ]
        second_answer = self._generate_json(prompt.system, retry_conversation, schema)
        try:
            return schema.model_validate_json(second_answer)
        except ValidationError as error:
            _log_validation_failure("LLM answer failed validation again; giving up", error)
            raise InvalidLlmOutputError(
                "The AI service returned an answer in an unexpected format. Try again."
            ) from error

    @abstractmethod
    def _generate_json(self, system: str, conversation: list[Turn], schema: type[BaseModel]) -> str:
        """Send the conversation and return the model's answer: JSON text for `schema`.

        Raises an LlmError subclass when the provider cannot produce an answer.
        """


def _correction_request(error: ValidationError) -> str:
    """The follow-up message that tells the model what was wrong with its answer."""
    return render_prompt(CORRECTION_PROMPT_FILE, errors=_describe_errors(error))


def _describe_errors(error: ValidationError) -> str:
    """One line per problem: where it is and what is wrong, without the offending value.

    The value is left out because it is text derived from the letter. The model does not
    need it, since it can see its own previous answer.
    """
    return bullet_list(
        f"{_location(detail['loc'])}: {detail['msg']}" for detail in _error_details(error)
    )


def _error_details(error: ValidationError) -> list[ErrorDetails]:
    """Each problem's location, message and type, without the value that caused it."""
    return error.errors(include_url=False, include_context=False, include_input=False)


def _location(path: tuple[int | str, ...]) -> str:
    """A field path such as ('deadlines', 0, 'date') written as 'deadlines.0.date'."""
    return ".".join(str(part) for part in path) or "(whole answer)"


def _log_validation_failure(message: str, error: ValidationError) -> None:
    """Log which fields failed. Locations and error types only: never values."""
    details = _error_details(error)
    logger.warning(
        message,
        extra={
            "error_count": error.error_count(),
            "error_locations": [_location(detail["loc"]) for detail in details],
            "error_types": [detail["type"] for detail in details],
        },
    )
