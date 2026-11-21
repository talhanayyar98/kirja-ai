"""Embeds text locally with the sentence-transformers model named in EMBEDDING_MODEL.

Why local: the knowledge base is public, but the questions embedded in Phase 5 come from
users and may describe their situation. Running the model in the backend means no text
is sent to an embedding service.

Two details matter for retrieval quality:
- Prefixes. e5 models expect "query: " before a question and "passage: " before a
  document, and retrieve worse without them (see the model card). They come from config,
  so a model without prefixes (BGE-M3) works by setting them to "".
- What a passage is. A chunk is embedded together with its heading path (page title and
  headings), because many chunks only make sense in context: "You can apply for it in
  MyTax" says nothing about what "it" is without the heading "Tax card".

Vectors are normalised to length 1, so cosine similarity and dot product agree.
"""

from typing import Protocol

from sentence_transformers import SentenceTransformer

from app.config import Settings


class TextEmbedder(Protocol):
    """What the ingester and the searches need from an embedder. Tests use a fake one."""

    @property
    def model_name(self) -> str:
        """The model ID, stored next to every vector it produced."""
        ...

    @property
    def fingerprint(self) -> str:
        """Everything that changes the vectors produced (model and prefixes).

        Part of each page's content hash, so changing any of it re-embeds every page.
        """
        ...

    @property
    def max_tokens(self) -> int:
        """Inputs longer than this many tokens are cut off by the model."""
        ...

    def embed_query(self, query: str) -> list[float]:
        """Embed a search query."""
        ...

    def embed_passages(self, passages: list[str]) -> list[list[float]]:
        """Embed documents (chunk texts), in order."""
        ...

    def count_passage_tokens(self, passage: str) -> int:
        """How many model tokens a passage is once its prefix is added."""
        ...


def passage_text(heading_path: str, text: str) -> str:
    """The text that is embedded for a chunk: its heading path, then its text."""
    return f"{heading_path}\n{text}"


class SentenceTransformerEmbedder:
    """The production embedder: a local sentence-transformers model."""

    def __init__(
        self, model: SentenceTransformer, model_name: str, query_prefix: str, passage_prefix: str
    ) -> None:
        """Wrap an already loaded model."""
        self._model = model
        self._model_name = model_name
        self._query_prefix = query_prefix
        self._passage_prefix = passage_prefix

    @classmethod
    def from_settings(cls, settings: Settings) -> "SentenceTransformerEmbedder":
        """Load the configured model. The first run downloads it from Hugging Face."""
        # trust_remote_code stays False (the default, written out on purpose): a model
        # repository must not be able to run its own Python code inside the backend.
        model = SentenceTransformer(settings.embedding_model, trust_remote_code=False)
        return cls(
            model,
            model_name=settings.embedding_model,
            query_prefix=settings.embedding_query_prefix,
            passage_prefix=settings.embedding_passage_prefix,
        )

    @property
    def model_name(self) -> str:
        """The model ID from EMBEDDING_MODEL."""
        return self._model_name

    @property
    def fingerprint(self) -> str:
        """The model ID and both prefixes; repr() makes an empty prefix visible as ''."""
        return f"{self._model_name}|{self._query_prefix!r}|{self._passage_prefix!r}"

    @property
    def max_tokens(self) -> int:
        """Longer inputs are cut off by the model; the ingester reports how many are."""
        limit = self._model.max_seq_length
        if limit is None:
            raise ValueError(f"{self._model_name} does not report a maximum input length")
        return limit

    def embed_query(self, query: str) -> list[float]:
        """Embed one search query, with the query prefix."""
        return self._encode([self._query_prefix + query])[0]

    def embed_passages(self, passages: list[str]) -> list[list[float]]:
        """Embed chunk texts, with the passage prefix."""
        return self._encode([self._passage_prefix + passage for passage in passages])

    def count_passage_tokens(self, passage: str) -> int:
        """How many model tokens a passage (with its prefix) is, special tokens included."""
        encoded = self._model.tokenizer(self._passage_prefix + passage)
        return len(encoded["input_ids"])

    def _encode(self, texts: list[str]) -> list[list[float]]:
        """Run the model and return plain lists of floats."""
        vectors = self._model.encode(
            texts, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False
        )
        return [[float(value) for value in vector] for vector in vectors]
