"""Heading-aware chunking with overlap; sizes come from config (CHUNK_TARGET_CHARS, ...).

Rules, and why (ADR-025):
- A chunk never crosses a heading. A section's text is about one thing, and its heading
  path tells the reader (and the embedding) what that thing is.
- A section that fits in `target_chars` is one chunk. A longer one is split between
  sentences, and the next chunk starts with up to `overlap_chars` of the previous chunk's
  last sentences, so an answer that spans the split is still found in one piece.
- A sentence longer than `target_chars` is split between words. A word longer than that
  is kept whole: cutting it would only produce nonsense.
- Sizes are in characters, not model tokens, so chunking does not depend on the embedding
  model. The ingester reports how many chunks exceed the model's token limit (ADR-025).
"""

import re
from dataclasses import dataclass

from app.knowledge.cleaner import CleanPage, Section

HEADING_SEPARATOR = " > "
PARAGRAPH_SEPARATOR = "\n"
SENTENCE_SEPARATOR = " "

# A sentence ends at ., ! or ? followed by whitespace and a capital letter or a digit.
# Requiring the capital keeps "esim. alla" and "n. 20 euroa" together, and dates such as
# 15.3.2027 contain no whitespace, so they are never split.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-ZÅÄÖ0-9])")


@dataclass(frozen=True)
class Chunk:
    """One piece of a page, ready to be embedded and stored."""

    position: int
    heading_path: str
    text: str


@dataclass(frozen=True)
class _Unit:
    """A sentence (or part of one), and whether it starts a new paragraph."""

    text: str
    starts_paragraph: bool


def chunk_page(page: CleanPage, target_chars: int, overlap_chars: int) -> list[Chunk]:
    """Split every section of `page` into chunks, numbered in page order."""
    chunks: list[Chunk] = []
    for section in page.sections:
        heading_path = HEADING_SEPARATOR.join(section.heading_path)
        for text in chunk_section(section, target_chars, overlap_chars):
            chunks.append(Chunk(position=len(chunks), heading_path=heading_path, text=text))
    return chunks


def chunk_section(section: Section, target_chars: int, overlap_chars: int) -> list[str]:
    """The texts of the chunks for one section."""
    units = _units(section.paragraphs, target_chars)
    whole_section = _join(units)
    if len(whole_section) <= target_chars:
        return [whole_section] if whole_section else []
    return _pack(units, target_chars, overlap_chars)


def _units(paragraphs: tuple[str, ...], target_chars: int) -> list[_Unit]:
    """Break paragraphs into sentences, and sentences that are too long into word runs."""
    units: list[_Unit] = []
    for paragraph in paragraphs:
        pieces = [
            piece
            for sentence in _SENTENCE_END.split(paragraph)
            for piece in _split_long_sentence(sentence, target_chars)
        ]
        for index, piece in enumerate(pieces):
            units.append(_Unit(text=piece, starts_paragraph=index == 0))
    return units


def _split_long_sentence(sentence: str, target_chars: int) -> list[str]:
    """Split a sentence between words into runs of at most `target_chars` characters."""
    if len(sentence) <= target_chars:
        return [sentence]
    runs: list[str] = []
    current: list[str] = []
    for word in sentence.split(" "):
        candidate = SENTENCE_SEPARATOR.join([*current, word])
        if current and len(candidate) > target_chars:
            runs.append(SENTENCE_SEPARATOR.join(current))
            current = [word]
        else:
            current.append(word)
    runs.append(SENTENCE_SEPARATOR.join(current))
    return runs


def _pack(units: list[_Unit], target_chars: int, overlap_chars: int) -> list[str]:
    """Fill chunks with whole units, repeating the tail of each chunk at the next one's start."""
    chunks: list[str] = []
    current: list[_Unit] = []
    for unit in units:
        if current and len(_join([*current, unit])) > target_chars:
            chunks.append(_join(current))
            room_for_overlap = target_chars - len(unit.text) - len(PARAGRAPH_SEPARATOR)
            current = _overlap_tail(current, min(overlap_chars, room_for_overlap))
        current.append(unit)
    chunks.append(_join(current))
    return chunks


def _overlap_tail(units: list[_Unit], max_chars: int) -> list[_Unit]:
    """The last units of a chunk whose joined text fits in `max_chars` (possibly none)."""
    tail: list[_Unit] = []
    for unit in reversed(units):
        candidate = [unit, *tail]
        if len(_join(candidate)) > max_chars:
            break
        tail = candidate
    return tail


def _join(units: list[_Unit]) -> str:
    """Join units back into text: a new line between paragraphs, a space within one."""
    parts: list[str] = []
    for index, unit in enumerate(units):
        if index > 0:
            separator = PARAGRAPH_SEPARATOR if unit.starts_paragraph else SENTENCE_SEPARATOR
            parts.append(separator)
        parts.append(unit.text)
    return "".join(parts)
