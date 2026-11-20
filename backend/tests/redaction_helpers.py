"""Helpers for redaction tests: gold files and turning placeholders back into values."""

import json
from dataclasses import dataclass

from app.schemas.letter import Redaction
from tests.constants import FIXTURE_LETTERS_DIR


@dataclass(frozen=True)
class GoldLetter:
    """A fictional fixture letter's text and what redaction should do to it."""

    text: str
    pii: dict[str, list[str]]
    must_keep: list[str]

    def all_pii_values(self) -> list[str]:
        """Every personal value in the letter, of any type."""
        return [value for values in self.pii.values() for value in values]


def load_gold_letter(name: str) -> GoldLetter:
    """Read eval/fixtures/letters/<name>.txt and <name>.gold.json."""
    gold = json.loads((FIXTURE_LETTERS_DIR / f"{name}.gold.json").read_text(encoding="utf-8"))
    text = (FIXTURE_LETTERS_DIR / f"{name}.txt").read_text(encoding="utf-8")
    return GoldLetter(text=text, pii=gold["pii"], must_keep=gold["must_keep"])


def restore(redacted_text: str, redactions: list[Redaction]) -> str:
    """Put the original values back, as the frontend will when showing the letter."""
    restored = redacted_text
    for redaction in redactions:
        restored = restored.replace(redaction.placeholder, redaction.original)
    return restored
