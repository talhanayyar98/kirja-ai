"""Nearest-neighbour search over chunk embeddings with pgvector.

Finds chunks that mean the same as the question even when they share no words with it.
The model is multilingual, but it matches a question best with passages in the same
language: in a smoke test, an English question about back-tax due dates found the
English vero.fi section first and the Finnish one only 16th of 36 (ADR-026). That is why
the key pages are ingested in both Finnish and English.
"""

from app.knowledge.embedder import TextEmbedder
from app.knowledge.repository import ChunkHit, Connection, nearest_chunks


def vector_search(
    connection: Connection, embedder: TextEmbedder, query: str, limit: int
) -> list[ChunkHit]:
    """The `limit` chunks most similar to `query`, most similar first."""
    query_embedding = embedder.embed_query(query)
    return nearest_chunks(connection, query_embedding, embedder.model_name, limit)
