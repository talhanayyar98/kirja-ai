"""The arithmetic behind the evaluation report. Pure functions, no models or database.

A share is None, not 0, when there is nothing to take a share of: "no deadlines were
extracted" and "every extracted deadline was wrong" are different results.
"""

import math
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass


def share(part: int, whole: int) -> float | None:
    """`part` / `whole`, or None if `whole` is 0."""
    return part / whole if whole else None


def percentile(values: Sequence[float], percent: int) -> float | None:
    """The nearest-rank percentile: the smallest value that `percent`% of values do not exceed.

    It is always a value that was really measured. With few values p95 is the slowest one.
    """
    if not values:
        return None
    rank = math.ceil(percent / 100 * len(values))
    return sorted(values)[max(rank, 1) - 1]


# --- Extraction ----------------------------------------------------------------------


@dataclass(frozen=True)
class FieldCounts:
    """How well one kind of item (say, deadlines) was extracted."""

    # Of the items the letter states, how many were extracted.
    expected: int = 0
    found: int = 0
    # Of the extracted items, how many the letter states.
    extracted: int = 0
    correct: int = 0

    def __add__(self, other: "FieldCounts") -> "FieldCounts":
        """The counts of two letters together."""
        return FieldCounts(
            expected=self.expected + other.expected,
            found=self.found + other.found,
            extracted=self.extracted + other.extracted,
            correct=self.correct + other.correct,
        )

    @property
    def precision(self) -> float | None:
        """The share of extracted items that are right."""
        return share(self.correct, self.extracted)

    @property
    def recall(self) -> float | None:
        """The share of expected items that were extracted."""
        return share(self.found, self.expected)


def compare[ExpectedT, ExtractedT](
    required: Sequence[ExpectedT],
    optional: Sequence[ExpectedT],
    extracted: Sequence[ExtractedT],
    is_same: Callable[[ExpectedT, ExtractedT], bool],
) -> FieldCounts:
    """Count what was found and what was right.

    Extracted items that match only an optional expected item are not counted at all.
    Matching is not one to one: "pay in two instalments" may be extracted as one action or
    as two, and both are right. The cost is that a duplicate is not counted as a mistake.
    """
    found = sum(any(is_same(item, candidate) for candidate in extracted) for item in required)
    correct = 0
    wrong = 0
    for candidate in extracted:
        if any(is_same(item, candidate) for item in required):
            correct += 1
        elif not any(is_same(item, candidate) for item in optional):
            wrong += 1
    return FieldCounts(
        expected=len(required), found=found, extracted=correct + wrong, correct=correct
    )


# --- Retrieval -----------------------------------------------------------------------


def rank_of_first(ranked_urls: Sequence[str], expected_urls: Collection[str]) -> int | None:
    """The position, from 1, of the first result from an expected page; None if there is none."""
    for rank, url in enumerate(ranked_urls, start=1):
        if url in expected_urls:
            return rank
    return None


def recall_at(ranks: Sequence[int | None], k: int) -> float | None:
    """The share of questions with an expected page among the first `k` results.

    The expected pages of one question are alternatives (often the same page in two
    languages), so finding one of them is finding the answer.
    """
    return share(sum(rank is not None and rank <= k for rank in ranks), len(ranks))


def mean_reciprocal_rank(ranks: Sequence[int | None]) -> float | None:
    """MRR: the mean of 1 / rank, with 0 for questions where no expected page was found."""
    if not ranks:
        return None
    return sum(1 / rank for rank in ranks if rank is not None) / len(ranks)
