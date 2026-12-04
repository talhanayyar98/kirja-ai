"""Checks that every citation marker in an answer maps to a source that was provided.

The LLM is told to cite after every claim, with [L3] for a line of the letter and [2] for
a knowledge-base passage. It can still get this wrong: cite a passage number it was never
given, cite the letter "[L]" without a line, write "[1, 2]", or cite nothing at all. None
of these can be shown to the user as a cited answer, because a citation that points
nowhere is worse than none. The answerer regenerates once on any problem found here,
and refuses if the second answer fails too (ADR-031).

What this check cannot do: confirm that a cited source actually supports the claim next
to it. That is faithfulness, which the evaluation estimates with an LLM judge.

How a bracketed token is read:
- [NAME_1], [HETU_2] and other redaction placeholders are not citations.
- [L3] and [2] are citations, valid if that source was provided.
- Anything else made only of digits, the letter L, spaces and separators ("[L]",
  "[1, 2]", "[1-3]", "[L2,L3]") is a citation in the wrong form.
- Other bracketed text ("[sic]") is left alone.
"""

import re
from dataclasses import dataclass

from app.privacy.redactor import PLACEHOLDER_PATTERN

# A short bracketed token on one line. Citations are a few characters long.
_BRACKETED = re.compile(r"\[([^\[\]\n]{1,20})\]")
_MARKER = re.compile(r"L\d+|\d+")
# Digits, L, spaces and separators; \u2013 is the en dash some answers use for ranges.
_CITATION_LIKE = re.compile(r"[L\d\s,;\-\u2013]+")


@dataclass(frozen=True)
class CitationCheck:
    """The result of checking one answer."""

    # Every valid source ID cited, in order of first citation, each once.
    cited_ids: tuple[str, ...]
    # One sentence per problem. They name source IDs only, never answer text, so they
    # are safe to log and to send back to the model.
    problems: tuple[str, ...]

    @property
    def is_valid(self) -> bool:
        """True when the answer cites at least one source and every citation is valid."""
        return not self.problems


def check_citations(answer: str, available_ids: frozenset[str]) -> CitationCheck:
    """Check every citation marker in `answer` against the IDs of the provided sources."""
    cited: list[str] = []
    problems: list[str] = []
    for token in _bracketed_tokens(answer):
        if _MARKER.fullmatch(token):
            if token not in available_ids:
                problems.append(f"[{token}] is not one of the sources you were given.")
            elif token not in cited:
                cited.append(token)
        elif _CITATION_LIKE.fullmatch(token):
            problems.append(
                f"[{token}] is not a valid citation: cite one source per pair of brackets, "
                "such as [L3] or [2]."
            )
    if not cited and not problems:
        problems.append("The answer cites no source; every claim needs a citation.")
    return CitationCheck(cited_ids=tuple(cited), problems=tuple(dict.fromkeys(problems)))


def remove_citation_markers(text: str) -> str:
    """`text` without its [L3] and [2] markers; placeholders stay.

    Used on earlier answers in the conversation: their numbers referred to the sources
    of an earlier question, and would be wrong for the current one.
    """
    without_markers = _BRACKETED.sub(_drop_if_marker, text)
    # Removing "[1]" from "due [1]." leaves "due ."; tidy only the space it left behind.
    return re.sub(r"[ \t]+([.,;:!?])", r"\1", re.sub(r"[ \t]{2,}", " ", without_markers)).strip()


def _bracketed_tokens(text: str) -> list[str]:
    """The contents of every short bracketed token that is not a redaction placeholder."""
    return [
        match.group(1).strip()
        for match in _BRACKETED.finditer(text)
        if not PLACEHOLDER_PATTERN.fullmatch(match.group(0))
    ]


def _drop_if_marker(match: re.Match[str]) -> str:
    """Replacement for re.sub: "" for a citation marker, the text unchanged otherwise."""
    token = match.group(1).strip()
    if _MARKER.fullmatch(token) or _CITATION_LIKE.fullmatch(token):
        return ""
    return match.group(0)
