"""Hybrid search: Reciprocal Rank Fusion (RRF) of vector and keyword results.

Why RRF (ADR-027): cosine similarity and ts_rank_cd are on different, incomparable
scales, so their scores cannot simply be added. RRF uses only each chunk's rank in each
list: score = sum over lists of 1 / (k + rank). A chunk ranked high by both searches beats
one ranked high by only one, and there is nothing to tune except k. k = 60 is the value
from the paper that introduced RRF (Cormack, Clarke and Büttcher, SIGIR 2009), where it
worked well across collections; it keeps the top few ranks from dominating.

The relevance gate (when the knowledge base has nothing good enough, so the chat must
refuse) is built in Phase 5, where it is calibrated against questions. Each result keeps
its vector similarity so that gate can use it.
"""

from dataclasses import dataclass

from app.knowledge.embedder import TextEmbedder
from app.knowledge.repository import ChunkHit, Connection
from app.retrieval.keyword_search import keyword_search
from app.retrieval.vector_search import vector_search

RRF_K = 60


@dataclass(frozen=True)
class HybridHit:
    """A chunk with its fused score and its rank (from 1) in each search, if it was found."""

    chunk: ChunkHit
    rrf_score: float
    vector_rank: int | None
    keyword_rank: int | None
    vector_similarity: float | None


def hybrid_search(
    connection: Connection,
    embedder: TextEmbedder,
    query: str,
    limit: int,
    candidates_per_search: int,
) -> list[HybridHit]:
    """The `limit` best chunks after fusing the top `candidates_per_search` of each search."""
    vector_hits = vector_search(connection, embedder, query, candidates_per_search)
    keyword_hits = keyword_search(connection, query, candidates_per_search)
    return reciprocal_rank_fusion(vector_hits, keyword_hits)[:limit]


def reciprocal_rank_fusion(
    vector_hits: list[ChunkHit], keyword_hits: list[ChunkHit]
) -> list[HybridHit]:
    """Merge two ranked lists into one, best RRF score first.

    Ties are broken by chunk_id so the order is deterministic.
    """
    vector_ranks = _ranks(vector_hits)
    keyword_ranks = _ranks(keyword_hits)
    chunks = {hit.chunk_id: hit for hit in [*keyword_hits, *vector_hits]}
    similarities = {hit.chunk_id: hit.score for hit in vector_hits}

    fused = [
        HybridHit(
            chunk=chunk,
            rrf_score=_rrf_score(vector_ranks.get(chunk_id), keyword_ranks.get(chunk_id)),
            vector_rank=vector_ranks.get(chunk_id),
            keyword_rank=keyword_ranks.get(chunk_id),
            vector_similarity=similarities.get(chunk_id),
        )
        for chunk_id, chunk in chunks.items()
    ]
    return sorted(fused, key=lambda hit: (-hit.rrf_score, hit.chunk.chunk_id))


def _ranks(hits: list[ChunkHit]) -> dict[int, int]:
    """chunk_id -> rank, starting at 1."""
    return {hit.chunk_id: rank for rank, hit in enumerate(hits, start=1)}


def _rrf_score(*ranks: int | None) -> float:
    """Sum of 1 / (k + rank) over the lists the chunk appears in."""
    return sum(1 / (RRF_K + rank) for rank in ranks if rank is not None)
