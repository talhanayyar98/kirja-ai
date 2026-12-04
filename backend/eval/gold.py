"""The gold data of the fictional letters: what the analysis should extract from each.

eval/fixtures/letters/<name>.gold.json holds it under "expected". Every item is found by
what the letter says, not by the model's wording:

- a deadline and an action by `quote`: text of the letter that states the item. An action
  can be stated in several places, so it lists several quotes, and any of them counts;
- an amount by its value, a reference number by its digits and letters.

`optional` items are ones a careful reader could list or leave out: a deadline for an
appeal the recipient need not make, the old rent next to the new one, the parts of a sum.
Listing them is not a mistake and leaving them out is not a miss. They were marked when
the letters were written, before any model was run on them.

The quotes contain no personal data, so they can be found in the redacted text.
"""

import datetime
import json
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict

LETTERS_DIR = Path(__file__).parent / "fixtures" / "letters"


class GoldItem(BaseModel):
    """What every kind of expected item has."""

    # A misspelt key would otherwise be ignored and quietly change the results.
    model_config = ConfigDict(extra="forbid")

    optional: bool = False


class GoldDeadline(GoldItem):
    """An expected deadline."""

    date: datetime.date
    quote: str


class GoldAmount(GoldItem):
    """An expected amount, in euros."""

    value: Decimal


class GoldReference(GoldItem):
    """An expected reference or case number."""

    number: str


class GoldAction(GoldItem):
    """An expected action, with every place in the letter that states it."""

    quotes: list[str]


class ExpectedAnalysis(BaseModel):
    """Everything the analysis of one letter should contain."""

    model_config = ConfigDict(extra="forbid")

    deadlines: list[GoldDeadline]
    amounts: list[GoldAmount]
    reference_numbers: list[GoldReference]
    actions: list[GoldAction]


def letter_names() -> list[str]:
    """Every fictional letter, in alphabetical order."""
    return sorted(path.stem for path in LETTERS_DIR.glob("*.txt"))


def load_expected(letter_name: str) -> ExpectedAnalysis:
    """The gold data of one letter."""
    gold = json.loads((LETTERS_DIR / f"{letter_name}.gold.json").read_text(encoding="utf-8"))
    return ExpectedAnalysis.model_validate(gold["expected"])
