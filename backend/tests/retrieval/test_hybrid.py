"""Tests for Reciprocal Rank Fusion. Pure functions: no database needed."""

from datetime import UTC, datetime

import pytest

from app.knowledge.repository import ChunkHit
from app.retrieval.hybrid import RRF_K, HybridHit, reciprocal_rank_fusion, relevant_hits


def hit(chunk_id: int, score: float = 0.5) -> ChunkHit:
    return ChunkHit(
        chunk_id=chunk_id,
        url=f"https://guide.example/{chunk_id}",
        organisation="Guide",
        title="Title",
        heading_path="Title",
        language="en",
        text=f"Chunk {chunk_id}",
        fetched_at=datetime(2026, 11, 21, tzinfo=UTC),
        score=score,
    )


def test_score_is_the_sum_of_reciprocal_ranks() -> None:
    fused = reciprocal_rank_fusion(vector_hits=[hit(1), hit(2)], keyword_hits=[hit(2)])

    scores = {result.chunk.chunk_id: result.rrf_score for result in fused}
    assert scores[1] == pytest.approx(1 / (RRF_K + 1))
    assert scores[2] == pytest.approx(1 / (RRF_K + 2) + 1 / (RRF_K + 1))


def test_chunk_found_by_both_searches_beats_one_found_by_only_one() -> None:
    # Chunk 1 is first in vector search only; chunk 2 is second in vector and first in
    # keyword search, so it wins.
    fused = reciprocal_rank_fusion(vector_hits=[hit(1), hit(2)], keyword_hits=[hit(2), hit(3)])

    assert [result.chunk.chunk_id for result in fused] == [2, 1, 3]


def test_ranks_and_vector_similarity_are_kept_for_each_result() -> None:
    fused = reciprocal_rank_fusion(vector_hits=[hit(1, score=0.91)], keyword_hits=[hit(2)])

    by_id = {result.chunk.chunk_id: result for result in fused}
    assert (by_id[1].vector_rank, by_id[1].keyword_rank) == (1, None)
    assert by_id[1].vector_similarity == pytest.approx(0.91)
    assert (by_id[2].vector_rank, by_id[2].keyword_rank) == (None, 1)
    assert by_id[2].vector_similarity is None


def test_ties_are_broken_by_chunk_id() -> None:
    # Both are first in one list each: equal scores.
    fused = reciprocal_rank_fusion(vector_hits=[hit(7)], keyword_hits=[hit(3)])

    assert [result.chunk.chunk_id for result in fused] == [3, 7]


def test_empty_inputs_give_no_results() -> None:
    assert reciprocal_rank_fusion([], []) == []


# --- Relevance gate -----------------------------------------------------------------------


def fused_hit(chunk_id: int, similarity: float | None) -> HybridHit:
    return HybridHit(
        chunk=hit(chunk_id),
        rrf_score=1 / (RRF_K + chunk_id),
        vector_rank=chunk_id if similarity is not None else None,
        keyword_rank=1,
        vector_similarity=similarity,
    )


def test_relevant_hits_keeps_only_hits_at_or_above_the_threshold_in_fused_order() -> None:
    hits = [fused_hit(1, 0.80), fused_hit(2, 0.90), fused_hit(3, 0.81), fused_hit(4, 0.70)]

    relevant = relevant_hits(hits, min_similarity=0.81)

    assert [result.chunk.chunk_id for result in relevant] == [2, 3]


def test_relevant_hits_drops_chunks_found_only_by_keyword_search() -> None:
    # A keyword-only hit has no similarity: it was not among the vector candidates.
    hits = [fused_hit(1, None), fused_hit(2, 0.85)]

    assert [result.chunk.chunk_id for result in relevant_hits(hits, 0.81)] == [2]


def test_relevant_hits_is_empty_when_nothing_is_similar_enough() -> None:
    assert relevant_hits([fused_hit(1, 0.79), fused_hit(2, 0.78)], 0.81) == []
