"""Helpers for redaction tests: gold files, a redactor with a fake name detector, and
turning placeholders back into values."""

import json
from dataclasses import dataclass

from app.privacy.detectors import Detection
from app.privacy.redactor import Redactor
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


def redactor_for_names(names: list[str]) -> Redactor:
    """A redactor whose name detector finds exactly `names` wherever they occur."""

    def find_names(text: str) -> list[Detection]:
        detections: list[Detection] = []
        for name in names:
            start = text.find(name)
            while start != -1:
                detections.append(Detection(start, start + len(name), "NAME", name))
                start = text.find(name, start + 1)
        return detections

    return Redactor(name_detector=find_names)


def restore(redacted_text: str, redactions: list[Redaction]) -> str:
    """Put the original values back, as the frontend will when showing the letter."""
    restored = redacted_text
    for redaction in redactions:
        restored = restored.replace(redaction.placeholder, redaction.original)
    return restored
