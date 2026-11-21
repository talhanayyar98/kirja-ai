"""Finds the numbers in a piece of letter text, written the Finnish way ('1 234,50') or
with a decimal point ('1234.50').

grounding.py uses this to check an amount: the number the LLM reports must be written in
the sentence it quotes. Like dates, the value shown to the user is the one read from the
letter.

Dates and redaction placeholders are removed before numbers are read, so "15.3.2027" does
not become the numbers 15.3 and 2027, and "[IBAN_1]" does not become 1.
"""

import re
from decimal import Decimal

from app.extraction.finnish_dates import find_dates

# An integer part, with optional groups of three digits separated by a space (Finnish
# style: "1 234 567"; also no-break and narrow no-break spaces, which PDFs use), then an
# optional decimal part of one or two digits after a comma or a point. The lookarounds
# stop a match from starting or ending inside a longer number.
_NUMBER = re.compile(
    r"(?<![\d.,])"
    r"(\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)"
    r"(?:[.,](\d{1,2}))?"
    r"(?![\d])"
)

_PLACEHOLDER = re.compile(r"\[[A-Z]+_\d+\]")


def find_numbers(text: str) -> list[Decimal]:
    """Every number written in `text`, apart from those inside dates and placeholders."""
    searchable = _blank_out_placeholders(_blank_out_dates(text))
    return [_to_decimal(match[1], match[2]) for match in _NUMBER.finditer(searchable)]


def _to_decimal(integer_part: str, decimal_part: str | None) -> Decimal:
    """'1 234' and '50' to Decimal('1234.50')."""
    digits = re.sub(r"\D", "", integer_part)
    if decimal_part is None:
        return Decimal(digits)
    return Decimal(f"{digits}.{decimal_part}")


def _blank_out_dates(text: str) -> str:
    """`text` with every date replaced by spaces of the same length."""
    for found in find_dates(text):
        text = text[: found.start] + " " * (found.end - found.start) + text[found.end :]
    return text


def _blank_out_placeholders(text: str) -> str:
    """`text` with every placeholder such as [IBAN_1] replaced by spaces."""
    return _PLACEHOLDER.sub(lambda match: " " * len(match[0]), text)
