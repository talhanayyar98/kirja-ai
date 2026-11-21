"""The shape the LLM must return when it extracts facts from a letter.

These models are the LLM's raw answer, before grounding. They are kept apart from the
response models in schemas/letter.py on purpose:

- The LLM never sets `verified`; there is no such field here for it to fill in.
- Every value here is a claim. extraction/grounding.py checks each one against the letter
  and builds the LetterAnalysis that the user sees from what survives.

The models are sent to the provider as a JSON schema (structured outputs), so the field
descriptions are instructions to the model too. They are never sent to the browser, so
they do not appear in the OpenAPI schema.
"""

import datetime
from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema, model_validator

# The LLM's output is derived from the letter. If it fails validation, the error must not
# copy letter content into an error message or a log line.
_KEEP_VALUES_OUT_OF_ERRORS = ConfigDict(hide_input_in_errors=True)

# Pydantic would describe a Decimal as "a number or a string". Showing the model a plain
# JSON number avoids answers like "412,50 €" that are strings but not numbers; Pydantic
# still parses the number into an exact Decimal.
JsonNumber = Annotated[Decimal, WithJsonSchema({"type": "number"})]

_QUOTE_DESCRIPTION = (
    "Text copied exactly from the letter, character for character, in the letter's own "
    "language, including any placeholders such as [NAME_1]."
)


class ExtractedDeadline(BaseModel):
    """A deadline as the LLM states it."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    date: datetime.date = Field(description="The deadline date.")
    description: str = Field(
        description="What must be done or paid by this date, in the output language."
    )
    source_quote: str = Field(
        description=f"{_QUOTE_DESCRIPTION} It must contain the date as the letter writes it."
    )


class ExtractedAmount(BaseModel):
    """An amount of money as the LLM states it."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    value: JsonNumber = Field(description="The amount as a number, e.g. 1234.50.")
    # The pattern is not enforced by the provider's schema (the SDK moves it into the
    # description); Pydantic enforces it, and a mismatch triggers the one retry.
    currency: str = Field(
        pattern=r"^[A-Z]{3}$",
        description="ISO 4217 currency code, e.g. EUR.",
    )
    description: str = Field(description="What the amount is for, in the output language.")
    source_quote: str = Field(
        description=f"{_QUOTE_DESCRIPTION} It must contain the amount as the letter writes it."
    )


class ExtractedAction(BaseModel):
    """Something the recipient must do, as the LLM states it."""

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    action: str = Field(description="The action, as a short instruction in the output language.")
    deadline_index: int | None = Field(
        ge=0,
        description="0-based index into `deadlines` of this action's deadline, or null.",
    )
    source_quote: str = Field(description=_QUOTE_DESCRIPTION)


class LetterExtraction(BaseModel):
    """Everything the LLM extracts from one letter.

    Every field is required (nullable where a value may be missing), so the JSON schema
    lists them all and the model cannot silently leave one out.
    """

    model_config = _KEEP_VALUES_OUT_OF_ERRORS

    sender: str | None = Field(
        description=(
            "The organisation that sent the letter, as the letter names it; null if not named."
        )
    )
    letter_type: str | None = Field(
        description='What kind of letter this is, e.g. "payment reminder", in the output language.'
    )
    summary: str = Field(description="A plain-language explanation, in the output language.")
    deadlines: list[ExtractedDeadline]
    amounts: list[ExtractedAmount]
    reference_numbers: list[str] = Field(
        description=(
            "Payment reference numbers and case numbers, each copied exactly from the "
            "letter without its label."
        )
    )
    required_actions: list[ExtractedAction]
    uncertainties: list[str] = Field(
        description="What could not be determined from the letter, in the output language."
    )

    @model_validator(mode="after")
    def deadline_indexes_point_at_deadlines(self) -> Self:
        """Every action's deadline_index must refer to an existing deadline.

        A JSON schema cannot express a rule that links two fields, so the provider cannot
        enforce it. Checking it here turns a dangling index into a validation error,
        which gives the model its one chance to correct the answer.
        """
        for position, action in enumerate(self.required_actions):
            index = action.deadline_index
            if index is not None and index >= len(self.deadlines):
                raise ValueError(
                    f"required_actions[{position}].deadline_index is {index}, but there "
                    f"are only {len(self.deadlines)} deadlines"
                )
        return self
