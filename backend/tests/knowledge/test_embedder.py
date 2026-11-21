"""Tests for the embedder's prefixes and passage format, with a fake model.

The real model is about 1 GB and is not loaded in tests; the fake records what it was
asked to encode, which is what these tests check.
"""

from typing import cast

import numpy as np
from numpy.typing import NDArray
from sentence_transformers import SentenceTransformer

from app.knowledge.embedder import SentenceTransformerEmbedder, passage_text


class FakeSentenceTransformer:
    """Stands in for SentenceTransformer: returns fixed unit vectors and records inputs."""

    max_seq_length = 512

    def __init__(self) -> None:
        self.encoded: list[str] = []
        self.encode_options: dict[str, object] = {}

    def encode(self, texts: list[str], **options: object) -> NDArray[np.float32]:
        self.encoded.extend(texts)
        self.encode_options = options
        return np.full((len(texts), 4), 0.5, dtype=np.float32)

    def tokenizer(self, text: str) -> dict[str, list[int]]:
        return {"input_ids": list(range(len(text.split()) + 2))}


def make_embedder(model: FakeSentenceTransformer) -> SentenceTransformerEmbedder:
    # cast: the fake implements only the parts of SentenceTransformer the embedder uses.
    return SentenceTransformerEmbedder(
        cast(SentenceTransformer, model),
        model_name="intfloat/multilingual-e5-base",
        query_prefix="query: ",
        passage_prefix="passage: ",
    )


def test_queries_get_the_query_prefix() -> None:
    model = FakeSentenceTransformer()

    make_embedder(model).embed_query("Milloin jäännösvero maksetaan?")

    assert model.encoded == ["query: Milloin jäännösvero maksetaan?"]


def test_passages_get_the_passage_prefix() -> None:
    model = FakeSentenceTransformer()

    make_embedder(model).embed_passages(["first", "second"])

    assert model.encoded == ["passage: first", "passage: second"]


def test_embeddings_are_requested_normalised_and_returned_as_floats() -> None:
    model = FakeSentenceTransformer()

    vectors = make_embedder(model).embed_passages(["text"])

    assert model.encode_options["normalize_embeddings"] is True
    assert vectors == [[0.5, 0.5, 0.5, 0.5]]
    assert all(isinstance(value, float) for value in vectors[0])


def test_token_count_includes_the_prefix() -> None:
    model = FakeSentenceTransformer()

    # Fake tokenizer: one token per word plus two special tokens.
    assert make_embedder(model).count_passage_tokens("three word passage") == 6


def test_fingerprint_changes_with_the_prefixes() -> None:
    model = FakeSentenceTransformer()
    with_prefixes = make_embedder(model)
    without_prefixes = SentenceTransformerEmbedder(
        cast(SentenceTransformer, model),
        model_name="intfloat/multilingual-e5-base",
        query_prefix="",
        passage_prefix="",
    )

    assert with_prefixes.fingerprint != without_prefixes.fingerprint


def test_passage_text_puts_the_heading_path_before_the_text() -> None:
    assert passage_text("Tax card > Applying", "Apply in MyTax.") == (
        "Tax card > Applying\nApply in MyTax."
    )
