"""Tests for the refusal message the backend writes when the chat does not answer."""

from typing import get_args

import pytest

from app.chat.refusals import REFUSAL_TEXTS, refusal_message
from app.schemas.letter import OutputLanguage


def test_every_output_language_has_a_refusal_text() -> None:
    assert set(REFUSAL_TEXTS) == set(get_args(OutputLanguage))


@pytest.mark.parametrize("language", get_args(OutputLanguage))
def test_the_message_names_the_sender_when_the_analysis_has_one(
    language: OutputLanguage,
) -> None:
    message = refusal_message(language, "Verohallinto")

    assert "Verohallinto" in message
    assert "{" not in message


@pytest.mark.parametrize("sender", [None, "", "   "])
def test_without_a_sender_the_message_refers_to_the_sender_of_the_letter(
    sender: str | None,
) -> None:
    assert refusal_message("en", sender) == (
        "I can't answer this from your letter or from the official guidance I have, "
        "and I won't guess. Please ask the sender of the letter directly."
    )


def test_braces_in_a_sender_name_are_inserted_as_they_are() -> None:
    assert refusal_message("en", "Firm {Oy}").endswith("Please ask the sender directly: Firm {Oy}.")
