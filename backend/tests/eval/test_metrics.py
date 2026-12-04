"""Tests for the evaluation's arithmetic: a wrong formula would make every report wrong."""

import pytest

from eval.metrics import (
    FieldCounts,
    compare,
    mean_reciprocal_rank,
    percentile,
    rank_of_first,
    recall_at,
)


def _same(first: str, second: str) -> bool:
    return first == second


def test_compare_counts_found_missed_and_wrong_items() -> None:
    counts = compare(["a", "b", "c"], [], ["a", "b", "x"], _same)
    assert counts == FieldCounts(expected=3, found=2, extracted=3, correct=2)
    assert counts.precision == pytest.approx(2 / 3)
    assert counts.recall == pytest.approx(2 / 3)


def test_optional_items_are_neither_rewarded_nor_penalised() -> None:
    with_optional = compare(["a"], ["b"], ["a", "b"], _same)
    without_optional = compare(["a"], ["b"], ["a"], _same)
    assert with_optional == without_optional == FieldCounts(1, 1, 1, 1)


def test_precision_is_unknown_when_nothing_was_extracted() -> None:
    counts = compare(["a"], [], [], _same)
    assert counts.precision is None
    assert counts.recall == 0


def test_counts_of_letters_add_up() -> None:
    assert FieldCounts(1, 1, 2, 1) + FieldCounts(2, 0, 1, 0) == FieldCounts(3, 1, 3, 1)


def test_rank_is_that_of_the_first_expected_page() -> None:
    assert rank_of_first(["x", "b", "a"], {"a", "b"}) == 2
    assert rank_of_first(["x"], {"a"}) is None


def test_recall_and_mrr_count_questions_without_a_result_as_zero() -> None:
    ranks = [1, 4, 6, None]
    assert recall_at(ranks, 5) == 0.5
    assert mean_reciprocal_rank(ranks) == pytest.approx((1 + 1 / 4 + 1 / 6) / 4)
    assert mean_reciprocal_rank([]) is None


def test_percentiles_are_measured_values() -> None:
    values = [float(value) for value in range(20, 0, -1)]
    assert percentile(values, 50) == 10
    assert percentile(values, 95) == 19
    assert percentile([3.0], 95) == 3
    assert percentile([], 50) is None
