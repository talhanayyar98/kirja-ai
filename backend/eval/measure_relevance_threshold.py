"""Measures how similar questions are to the knowledge base and to letters, to choose the
chat's relevance threshold (RETRIEVAL_MIN_SIMILARITY).

Run from backend/, with the database running and the knowledge base ingested:
    uv run python -m eval.measure_relevance_threshold

The chat sends a knowledge-base chunk to the LLM only if its cosine similarity to the
question reaches the threshold (ADR-030). A question passes the gate exactly when its
most similar chunk does, so the number measured per question is its top-1 vector
similarity, from the same search the chat uses. The questions are in
eval/relevance_calibration.yaml, in three groups: answerable, unrelated and near misses.

The second part asks whether the same test could tell when a question is about the
letter: each fixture letter (text-layer PDF, redacted as the pipeline does it) is split
into lines, and a question's score is its best similarity to any line. Questions about
the letter, generic questions ("What does this letter mean?") and the unrelated
questions are compared.

Results are recorded by hand in docs/ARCHITECTURE.md (ADR-030).
"""

import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import yaml

from app.config import get_settings
from app.db.session import connect
from app.knowledge.embedder import SentenceTransformerEmbedder, TextEmbedder
from app.knowledge.repository import Connection
from app.privacy.redactor import Redactor
from app.retrieval.vector_search import vector_search
from eval.gold import LETTERS_DIR
from eval.measure_grounding_threshold import read_redacted

QUESTIONS_FILE = Path(__file__).parent / "relevance_calibration.yaml"
THRESHOLDS = (0.78, 0.79, 0.80, 0.81, 0.82, 0.83, 0.84, 0.85)


@dataclass(frozen=True)
class Scored:
    """A question, its best similarity, and what it was most similar to."""

    question: str
    similarity: float
    best_match: str


def score_knowledge_base(
    connection: Connection, embedder: TextEmbedder, questions: Sequence[str]
) -> list[Scored]:
    """Each question's most similar chunk, from the chat's own vector search."""
    scored = []
    for question in questions:
        best = vector_search(connection, embedder, question, limit=1)[0]
        scored.append(Scored(question, best.score, f"[{best.language}] {best.heading_path}"))
    return scored


def score_letter(
    embedder: TextEmbedder, letter_text: str, questions: Sequence[str]
) -> list[Scored]:
    """Each question's best similarity to any non-empty line of the letter."""
    lines = [line.strip() for line in letter_text.splitlines() if line.strip()]
    line_vectors = embedder.embed_passages(lines)
    scored = []
    for question in questions:
        query = embedder.embed_query(question)
        # The vectors are normalised, so the dot product is the cosine similarity.
        similarities = [
            sum(q * p for q, p in zip(query, line, strict=True)) for line in line_vectors
        ]
        best_index = max(range(len(lines)), key=lambda index: similarities[index])
        scored.append(Scored(question, similarities[best_index], lines[best_index]))
    return scored


def print_group(name: str, scored: list[Scored]) -> None:
    """Summary statistics of one group, then every question, lowest first."""
    values = [item.similarity for item in scored]
    print(
        f"\n{name}: {len(values)} questions, min {min(values):.3f}, "
        f"median {statistics.median(values):.3f}, max {max(values):.3f}"
    )
    for item in sorted(scored, key=lambda item: item.similarity):
        print(f"  {item.similarity:.3f}  {item.question}  ->  {item.best_match[:70]}")


def print_sweep(groups: dict[str, list[Scored]]) -> None:
    """For each candidate threshold, how many questions of each group reach it."""
    names = list(groups)
    print("\nThreshold | " + " | ".join(f"{name} passing" for name in names))
    for threshold in THRESHOLDS:
        counts = [
            f"{sum(item.similarity >= threshold for item in groups[name])}/{len(groups[name])}"
            for name in names
        ]
        print(f"{threshold:.2f} | " + " | ".join(counts))


def main() -> None:
    """Score every calibration question and print the report."""
    settings = get_settings()
    questions = yaml.safe_load(QUESTIONS_FILE.read_text(encoding="utf-8"))
    embedder = SentenceTransformerEmbedder.from_settings(settings)

    kb = questions["knowledge_base"]
    with connect(settings.database_url, settings.db_connect_timeout_seconds) as connection:
        kb_groups = {
            name: score_knowledge_base(connection, embedder, kb[name])
            for name in ("answerable", "unrelated", "near_miss")
        }
    print("=== Knowledge base: top-1 cosine similarity per question")
    for name, scored in kb_groups.items():
        print_group(name, scored)
    print_sweep(kb_groups)

    redactor = Redactor.with_spacy_names()
    letter_groups: dict[str, list[Scored]] = {
        "about the letter": [],
        "generic": [],
        "unrelated": [],
    }
    for letter, letter_questions in questions["letters"].items():
        text = read_redacted(LETTERS_DIR / f"{letter}_text_layer.pdf", redactor)
        letter_groups["about the letter"] += score_letter(embedder, text, letter_questions)
        letter_groups["generic"] += score_letter(
            embedder, text, questions["generic_letter_questions"]
        )
        letter_groups["unrelated"] += score_letter(embedder, text, kb["unrelated"])
    print("\n=== Letters: best cosine similarity to any line of the fixture letter")
    for name, scored in letter_groups.items():
        print_group(name, scored)
    print_sweep(letter_groups)


if __name__ == "__main__":
    main()
