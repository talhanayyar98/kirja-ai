"""Fakes for the chat tests: a knowledge-base search with scripted results, and builders.

The fake search stands in for hybrid search over Postgres, so the answerer and the
endpoint can be tested without a database or the embedding model. The SQL behind the
real search is tested in tests/retrieval/test_search_database.py.
"""

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.knowledge.repository import ChunkHit
from app.retrieval.hybrid import HybridHit

FETCHED_AT = datetime(2026, 11, 21, 12, 0, tzinfo=UTC)
FAKE_ORGANISATION = "Verohallinto (Finnish Tax Administration)"
FAKE_LICENCE = "Free reuse; not protected by copyright (vero.fi terms of use)"
FAKE_LICENCES = {FAKE_ORGANISATION: FAKE_LICENCE}


@dataclass
class FakeSearch:
    """Returns the same hits for every question, and records the questions it was given.

    If `error` is set, raises it instead, as the real search does when Postgres fails.
    """

    hits: list[HybridHit] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    error: Exception | None = None

    def __call__(self, question: str) -> list[HybridHit]:
        self.questions.append(question)
        if self.error is not None:
            raise self.error
        return list(self.hits)


def guidance_hit(
    chunk_id: int,
    similarity: float | None,
    text: str = "Pay the back tax by the due date shown in MyTax.",
    *,
    keyword_rank: int | None = None,
) -> HybridHit:
    """A fused search result for a vero.fi chunk with the given vector similarity."""
    chunk = ChunkHit(
        chunk_id=chunk_id,
        url=f"https://www.vero.fi/en/fake-page-{chunk_id}",
        organisation=FAKE_ORGANISATION,
        title="How to pay a back tax",
        heading_path=f"How to pay a back tax > Section {chunk_id}",
        language="en",
        text=text,
        fetched_at=FETCHED_AT,
        score=similarity if similarity is not None else 1.0,
    )
    return HybridHit(
        chunk=chunk,
        rrf_score=1 / (60 + chunk_id),
        vector_rank=chunk_id if similarity is not None else None,
        keyword_rank=keyword_rank,
        vector_similarity=similarity,
    )


def model_answer_json(answer: str, *, answer_found: bool = True) -> str:
    """A ModelAnswer as the LLM would return it."""
    return json.dumps({"answer_found": answer_found, "answer": answer})


NOT_FOUND_JSON = model_answer_json("", answer_found=False)
