"""FastAPI dependencies shared by the routers: the models and services a request needs.

Each one is cached, so the process loads a model or builds a client once, and each is a
dependency, so tests can replace it with a fake (app.dependency_overrides) and never
load a model, open a database connection or call the real LLM.
"""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from app.chat.answerer import Search
from app.config import Settings, get_settings
from app.db.session import connect
from app.knowledge.embedder import SentenceTransformerEmbedder, TextEmbedder
from app.knowledge.sources import load_sources
from app.llm.anthropic_provider import AnthropicProvider
from app.llm.provider import LlmProvider
from app.privacy.redactor import Redactor
from app.retrieval.hybrid import HybridHit, hybrid_search


@lru_cache
def get_redactor() -> Redactor:
    """The process-wide redactor. Cached because loading the spaCy model takes seconds."""
    return Redactor.with_spacy_names()


@lru_cache
def get_llm_provider() -> LlmProvider:
    """The process-wide LLM provider. Cached so every request shares one HTTP client."""
    return AnthropicProvider.from_settings(get_settings())


@lru_cache
def get_embedder() -> TextEmbedder:
    """The process-wide embedding model (EMBEDDING_MODEL), loaded once: it is about 1 GB.

    Questions are embedded with the same local model as the knowledge base, so a
    question never leaves the backend to be embedded.
    """
    return SentenceTransformerEmbedder.from_settings(get_settings())


@lru_cache
def get_source_licences() -> dict[str, str]:
    """Organisation name -> licence, from sources.yaml, for the chat's citations."""
    return load_sources().licences_by_name()


def get_knowledge_search(
    settings: Annotated[Settings, Depends(get_settings)],
    embedder: Annotated[TextEmbedder, Depends(get_embedder)],
) -> Search:
    """A search over the knowledge base that holds a database connection only while it runs.

    The connection is opened per search rather than per request, so it is not held open
    during the LLM call that follows, which takes seconds. A pool would save the few
    milliseconds of connecting; that is left until load makes it matter (Phase 9).
    """

    def search(question: str) -> list[HybridHit]:
        candidates = settings.retrieval_candidates_per_search
        with connect(settings.database_url, settings.db_connect_timeout_seconds) as connection:
            # Every fused candidate is returned (at most two lists' worth); the chat's
            # relevance gate decides which of them it may use.
            return hybrid_search(
                connection,
                embedder,
                question,
                limit=2 * candidates,
                candidates_per_search=candidates,
            )

    return search
