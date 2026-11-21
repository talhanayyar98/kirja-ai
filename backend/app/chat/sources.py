"""The sources one chat answer may cite: the letter's lines and the relevant guidance chunks.

A module of its own (the spec's file list has none) because the same numbering is used
three times and must never drift: when the sources are written into the prompt, when
citation_check.py decides which markers are valid, and when cited markers become
citations in the response.

Why the letter is cited by line ([L3]) rather than as one source ([L]): a citation then
points at the exact text it relies on, which the UI can highlight (Phase 7), and the
backend can check the marker without any fuzzy matching. Lines are used because they are
the one unit that every way of reading a letter keeps: a PDF's text layer has no blank
lines between paragraphs, OCR output does, and both keep the letter's line breaks.
"""

from dataclasses import dataclass

from app.retrieval.hybrid import HybridHit
from app.schemas.chat import Citation, GuidanceCitation, LetterCitation

LETTER_ID_PREFIX = "L"


@dataclass(frozen=True)
class ChatSources:
    """The numbered sources of one answer."""

    letter_lines: tuple[str, ...]
    guidance: tuple[HybridHit, ...]
    # Organisation name -> licence, from sources.yaml.
    licences: dict[str, str]

    @classmethod
    def build(
        cls, letter_text: str, guidance: list[HybridHit], licences: dict[str, str]
    ) -> "ChatSources":
        """Number the letter's non-empty lines and the guidance chunks."""
        return cls(
            letter_lines=tuple(letter_lines(letter_text)),
            guidance=tuple(guidance),
            licences=licences,
        )

    @property
    def is_empty(self) -> bool:
        """True when there is nothing to answer from."""
        return not self.letter_lines and not self.guidance

    @property
    def ids(self) -> frozenset[str]:
        """Every valid marker: L1..Ln for the letter, 1..k for the guidance."""
        letter_ids = {
            f"{LETTER_ID_PREFIX}{number}" for number in range(1, len(self.letter_lines) + 1)
        }
        guidance_ids = {str(number) for number in range(1, len(self.guidance) + 1)}
        return frozenset(letter_ids | guidance_ids)

    def letter_prompt_block(self) -> str:
        """The letter as the prompt shows it: one numbered line per line."""
        if not self.letter_lines:
            return "(No text could be read from the letter.)"
        return "\n".join(
            f"[{LETTER_ID_PREFIX}{number}] {line}"
            for number, line in enumerate(self.letter_lines, start=1)
        )

    def guidance_prompt_block(self) -> str:
        """The guidance chunks as the prompt shows them, each with its ID and origin."""
        if not self.guidance:
            return "(No guidance passage was relevant enough to this question.)"
        blocks = []
        for number, hit in enumerate(self.guidance, start=1):
            chunk = hit.chunk
            blocks.append(
                f'<source id="{number}">\n'
                f"Organisation: {chunk.organisation}\n"
                f"Page: {chunk.title}\n"
                f"Section: {chunk.heading_path}\n"
                f"Language: {chunk.language}\n"
                f"Text: {chunk.text}\n"
                "</source>"
            )
        return "\n\n".join(blocks)

    def citations(self, cited_ids: tuple[str, ...]) -> list[Citation]:
        """The citation for each cited ID, in the order given. IDs must be valid."""
        return [self._citation(source_id) for source_id in cited_ids]

    def _citation(self, source_id: str) -> Citation:
        """One citation, built from the source the ID refers to."""
        if source_id.startswith(LETTER_ID_PREFIX):
            line_number = int(source_id.removeprefix(LETTER_ID_PREFIX))
            return LetterCitation(
                id=source_id, line_number=line_number, text=self.letter_lines[line_number - 1]
            )
        chunk = self.guidance[int(source_id) - 1].chunk
        return GuidanceCitation(
            id=source_id,
            url=chunk.url,
            organisation=chunk.organisation,
            title=chunk.title,
            heading_path=chunk.heading_path,
            text=chunk.text,
            licence=self.licences.get(chunk.organisation),
            fetched_at=chunk.fetched_at,
        )


def letter_lines(letter_text: str) -> list[str]:
    """The letter's non-empty lines, without surrounding whitespace, in order.

    The UI counts lines the same way (non-empty lines of redacted_text, from 1) to find
    a cited line.
    """
    return [line.strip() for line in letter_text.splitlines() if line.strip()]
