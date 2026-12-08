"""Asks the LLM to extract a LetterExtraction from the redacted letter text.

This module only builds the request and returns the model's validated answer.
Validation against the schema (and the one retry) happens in LlmProvider;
checking the answer against the letter happens in grounding.py.

It must only ever be given redacted text. app/pipeline.py guarantees that by calling it
after the redactor and with nothing else.
"""

from app.llm.prompt_files import load_prompt
from app.llm.provider import LlmProvider, Prompt
from app.schemas.extraction import LetterExtraction
from app.schemas.letter import OutputLanguage

EXTRACTION_PROMPT_FILE = "extract_letter.md"

# The model is told the language's name, which is less ambiguous than a two-letter code.
LANGUAGE_NAMES: dict[OutputLanguage, str] = {
    "en": "English",
    "fi": "Finnish (suomi)",
    "sv": "Swedish (svenska)",
    "uk": "Ukrainian (українська)",
    "ru": "Russian (русский)",
    "et": "Estonian (eesti)",
    "ar": "Arabic (العربية)",
}


def output_language_tag(output_language: OutputLanguage) -> str:
    """The <output_language> tag that opens every user message sent to the model."""
    return f"<output_language>{LANGUAGE_NAMES[output_language]}</output_language>"


def extract_letter(
    redacted_text: str, output_language: OutputLanguage, provider: LlmProvider
) -> LetterExtraction:
    """The LLM's structured reading of the letter, validated but not yet grounded."""
    prompt = Prompt(
        system=load_prompt(EXTRACTION_PROMPT_FILE),
        user=build_user_message(redacted_text, output_language),
    )
    return provider.complete_structured(prompt, LetterExtraction)


def build_user_message(redacted_text: str, output_language: OutputLanguage) -> str:
    """The request: the output language and the letter, each in its own tag.

    The letter is wrapped in tags so the system prompt can say precisely which text is
    the letter (data) and which is instructions. Both values vary per request, so they
    go here and the system prompt stays the same on every call.
    """
    return f"{output_language_tag(output_language)}\n\n<letter>\n{redacted_text}\n</letter>"
