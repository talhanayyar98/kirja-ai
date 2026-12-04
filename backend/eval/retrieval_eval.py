"""Evaluates the knowledge-base search: does it find the page that answers a question?

The searches are compared on the same questions: vector search alone, keyword search
alone, and the hybrid of the two that the chat uses. A fourth result shows the hybrid after
the relevance gate, which is all the chat's LLM gets to see. Needs the database and the
embedding model, but no LLM.
"""

import time
from collections.abc import Sequence
from dataclasses import dataclass

from app.config import Settings
from app.db.session import connect
from app.knowledge.embedder import TextEmbedder
from app.knowledge.repository import Connection
from app.retrieval.hybrid import reciprocal_rank_fusion, relevant_hits
from app.retrieval.keyword_search import keyword_search
from app.retrieval.vector_search import vector_search
from eval.metrics import rank_of_first
from eval.questions import EvalQuestions, Question

VECTOR = "Vector only"
KEYWORD = "Keyword only"
HYBRID = "Hybrid"
GATED = "Hybrid after the relevance gate"
SEARCHES = (VECTOR, KEYWORD, HYBRID, GATED)


@dataclass(frozen=True)
class SearchedQuestion:
    """What each search found for one question."""

    question: Question
    # Search name -> the page of each chunk found, best chunk first.
    urls: dict[str, list[str]]
    # How long the hybrid search took, including embedding the question.
    seconds: float

    def rank(self, search: str) -> int | None:
        """Where `search` ranked the first chunk of a page that answers the question."""
        return rank_of_first(self.urls[search], self.question.sources)

    @property
    def passes_gate(self) -> bool:
        """True if the chat's LLM would be given any guidance for this question."""
        return bool(self.urls[GATED])


@dataclass(frozen=True)
class RetrievalResults:
    """The searches for the questions guidance answers, and for those nothing answers."""

    guidance: list[SearchedQuestion]
    refuse: list[SearchedQuestion]


def evaluate_retrieval(
    questions: EvalQuestions, embedder: TextEmbedder, settings: Settings
) -> RetrievalResults:
    """Run every search for every question."""
    # The first query a process embeds is slower than the rest; it should not count.
    embedder.embed_query("warm-up")
    with connect(settings.database_url, settings.db_connect_timeout_seconds) as connection:

        def search_all(group: Sequence[Question]) -> list[SearchedQuestion]:
            return [search_question(connection, embedder, question, settings) for question in group]

        return RetrievalResults(
            guidance=search_all(questions.guidance), refuse=search_all(questions.refuse)
        )


def search_question(
    connection: Connection, embedder: TextEmbedder, question: Question, settings: Settings
) -> SearchedQuestion:
    """Search for one question in every way."""
    limit = settings.retrieval_candidates_per_search
    started = time.perf_counter()
    vector_hits = vector_search(connection, embedder, question.question, limit)
    keyword_hits = keyword_search(connection, question.question, limit)
    hybrid_hits = reciprocal_rank_fusion(vector_hits, keyword_hits)
    seconds = time.perf_counter() - started

    gated_hits = relevant_hits(hybrid_hits, settings.retrieval_min_similarity)
    return SearchedQuestion(
        question=question,
        urls={
            VECTOR: [hit.url for hit in vector_hits],
            KEYWORD: [hit.url for hit in keyword_hits],
            # Fusion merges two lists; cut to the length of one, so all searches are
            # judged on equally many results.
            HYBRID: [hit.chunk.url for hit in hybrid_hits[:limit]],
            GATED: [hit.chunk.url for hit in gated_hits[: settings.chat_max_guidance_chunks]],
        },
        seconds=seconds,
    )
