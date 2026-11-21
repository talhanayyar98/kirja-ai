"""Runs every detector and returns the redacted text plus the placeholder mapping.

Why redact at all: the letter's text will be sent to an external LLM (Phase 3). Personal
data is replaced with typed placeholders such as [HETU_1] and [NAME_2] first, so the
provider never receives it. The model can still reason about the letter ("pay to
account [IBAN_1]"), and the user's browser gets the mapping back to show the real values.

The mapping lives only in the objects returned for one request. It is never logged and
never stored; the only thing logged about redaction is how many values of each type
were replaced.

Text that already contains placeholders (the redacted letter and the conversation that
the chat sends back, Phase 5) can be redacted again safely: existing placeholders are
left as they are, and new ones are numbered after the highest number already used for
their type, so [NAME_1] can never stand for two different values.
"""

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import cast, get_args

from app.privacy.detectors import (
    Detection,
    SpacyNameDetector,
    detect_emails,
    detect_hetus,
    detect_ibans,
    detect_phone_numbers,
    detect_postal_addresses,
)
from app.schemas.letter import PiiType, Redaction

DetectorFunction = Callable[[str], list[Detection]]

# A placeholder as this module writes it, such as [NAME_2]: the type, then the number.
PLACEHOLDER_PATTERN = re.compile(rf"\[({'|'.join(get_args(PiiType))})_(\d+)\]")

# When two detections overlap, the one with the lower number wins. Checksum-validated
# and strict patterns are more trustworthy than the statistical name model.
_PRIORITY: dict[PiiType, int] = {
    "HETU": 0,
    "IBAN": 1,
    "EMAIL": 2,
    "PHONE": 3,
    "ADDRESS": 4,
    "NAME": 5,
}

PATTERN_DETECTORS: tuple[DetectorFunction, ...] = (
    detect_hetus,
    detect_ibans,
    detect_emails,
    detect_phone_numbers,
    detect_postal_addresses,
)


@dataclass(frozen=True)
class RedactedDocument:
    """Redacted page texts, plus the mapping from each placeholder to its original value."""

    pages: list[str]
    redactions: list[Redaction]

    def counts(self) -> dict[PiiType, int]:
        """How many distinct values of each type were replaced."""
        return dict(Counter(redaction.type for redaction in self.redactions))


class Redactor:
    """Replaces personal data with placeholders, consistently across a document's pages."""

    def __init__(self, name_detector: DetectorFunction) -> None:
        """Use the pattern detectors plus `name_detector` (spaCy in production)."""
        self._detectors = (*PATTERN_DETECTORS, name_detector)

    @classmethod
    def with_spacy_names(cls) -> "Redactor":
        """The production redactor, with spaCy's Finnish model for names."""
        return cls(name_detector=SpacyNameDetector.load())

    def redact_pages(self, pages: list[str]) -> RedactedDocument:
        """Redact each page. The same value gets the same placeholder on every page.

        `redactions` lists only the placeholders created by this call, not the ones the
        pages already contained.
        """
        placeholders = _PlaceholderRegistry(numbers_in_use=highest_placeholder_numbers(pages))
        redacted_pages = [self._redact_text(page, placeholders) for page in pages]
        return RedactedDocument(pages=redacted_pages, redactions=placeholders.redactions)

    def detect(self, text: str) -> list[Detection]:
        """All non-overlapping detections in `text`, ordered by position.

        Detections that touch an existing placeholder are dropped: a placeholder is
        never redacted again, whatever a detector makes of it.
        """
        found = [detection for detector in self._detectors for detection in detector(text)]
        placeholders = [match.span() for match in PLACEHOLDER_PATTERN.finditer(text)]
        outside_placeholders = [
            detection
            for detection in found
            if all(detection.end <= start or detection.start >= end for start, end in placeholders)
        ]
        return resolve_overlaps(outside_placeholders)

    def _redact_text(self, text: str, placeholders: "_PlaceholderRegistry") -> str:
        """Replace every detection in `text` with its placeholder."""
        parts: list[str] = []
        cursor = 0
        for detection in self.detect(text):
            parts.append(text[cursor : detection.start])
            parts.append(placeholders.placeholder_for(detection))
            cursor = detection.end
        parts.append(text[cursor:])
        return "".join(parts)


def highest_placeholder_numbers(texts: list[str]) -> Counter[PiiType]:
    """The highest placeholder number already used in `texts`, per type."""
    highest: Counter[PiiType] = Counter()
    for text in texts:
        for match in PLACEHOLDER_PATTERN.finditer(text):
            # The pattern only matches the PiiType names, so the cast is safe.
            pii_type = cast(PiiType, match.group(1))
            highest[pii_type] = max(highest[pii_type], int(match.group(2)))
    return highest


def resolve_overlaps(detections: list[Detection]) -> list[Detection]:
    """Keep the most trustworthy detection wherever detections overlap.

    Detections are considered in priority order (then longest first), and one is kept
    only if it does not overlap anything already kept.
    """
    by_preference = sorted(
        detections,
        key=lambda d: (_PRIORITY[d.pii_type], -(d.end - d.start), d.start),
    )
    kept: list[Detection] = []
    for candidate in by_preference:
        if all(candidate.end <= other.start or candidate.start >= other.end for other in kept):
            kept.append(candidate)
    return sorted(kept, key=lambda d: d.start)


class _PlaceholderRegistry:
    """Hands out placeholders like [NAME_1] and remembers which value each one stands for."""

    def __init__(self, numbers_in_use: Counter[PiiType]) -> None:
        """Start each type's numbering after the highest number already in use."""
        self._placeholder_by_value: dict[tuple[PiiType, str], str] = {}
        self._count_by_type: Counter[PiiType] = Counter(numbers_in_use)
        self.redactions: list[Redaction] = []

    def placeholder_for(self, detection: Detection) -> str:
        """The placeholder for this value; a value seen before reuses its placeholder."""
        key = (detection.pii_type, _comparable(detection.text))
        existing = self._placeholder_by_value.get(key)
        if existing is not None:
            return existing

        self._count_by_type[detection.pii_type] += 1
        placeholder = f"[{detection.pii_type}_{self._count_by_type[detection.pii_type]}]"
        self._placeholder_by_value[key] = placeholder
        self.redactions.append(
            Redaction(placeholder=placeholder, type=detection.pii_type, original=detection.text)
        )
        return placeholder


def _comparable(value: str) -> str:
    """Ignore case, spacing and punctuation, so "040 123 4567" equals "040-1234567"."""
    return re.sub(r"[\W_]+", "", value).casefold()
