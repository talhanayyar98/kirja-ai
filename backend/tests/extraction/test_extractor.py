"""Tests for building the extraction request (no LLM is called)."""

from typing import get_args

from app.extraction.extractor import LANGUAGE_NAMES, build_user_message, extract_letter
from app.llm.prompt_files import PROMPTS_DIR
from app.schemas.letter import OutputLanguage
from tests.llm_fakes import FakeLlmProvider, extraction_json


def test_every_output_language_has_a_name() -> None:
    assert set(LANGUAGE_NAMES) == set(get_args(OutputLanguage))


def test_user_message_holds_the_language_and_the_letter_in_tags() -> None:
    message = build_user_message("Maksa summa viimeistään 15.3.2027.", "fi")

    assert message == (
        "<output_language>Finnish (suomi)</output_language>\n\n"
        "<letter>\nMaksa summa viimeistään 15.3.2027.\n</letter>"
    )


def test_extraction_uses_the_prompt_file_and_returns_the_validated_answer() -> None:
    provider = FakeLlmProvider(answers=[extraction_json(sender="Verohallinto")])

    extraction = extract_letter("Kirjeen teksti.", "en", provider)

    assert extraction.sender == "Verohallinto"
    [call] = provider.calls
    assert call.system == (PROMPTS_DIR / "extract_letter.md").read_text(encoding="utf-8")
    assert "<letter>\nKirjeen teksti.\n</letter>" in call.conversation[0].text


def test_system_prompt_is_the_same_for_every_letter_and_language() -> None:
    provider = FakeLlmProvider()

    extract_letter("Ensimmäinen kirje.", "en", provider)
    extract_letter("Toinen kirje.", "ar", provider)

    assert provider.calls[0].system == provider.calls[1].system
