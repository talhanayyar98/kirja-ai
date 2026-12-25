"""CLI: python -m app.retrieval.debug "query" prints vector, keyword and hybrid results side by
side.

A development tool for seeing why a chunk was or was not found: each column shows the
search's own score, and the hybrid column shows the chunk's rank in each search (v = vector,
k = keyword, - = not found), so the effect of the fusion can be read directly.
"""

import argparse
import shutil
import sys
import textwrap
from collections.abc import Sequence
from itertools import zip_longest

from app.config import get_settings
from app.db.session import connect
from app.knowledge.embedder import SentenceTransformerEmbedder
from app.knowledge.repository import ChunkHit
from app.logging_setup import configure_logging
from app.retrieval.hybrid import HybridHit, reciprocal_rank_fusion
from app.retrieval.keyword_search import keyword_search
from app.retrieval.vector_search import vector_search

COLUMN_GAP = "  "
LINES_PER_CELL = 4
MIN_COLUMN_WIDTH = 30


def parse_arguments(argv: Sequence[str]) -> argparse.Namespace:
    """The query and how many results to show."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("query", help="A question, in any language the knowledge base covers")
    parser.add_argument("--limit", type=int, default=5, help="Results per column (default 5)")
    parser.add_argument(
        "--candidates",
        type=int,
        default=20,
        help="Results taken from each search before fusion (default 20)",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str]) -> None:
    """Run the three searches for one query and print them as three columns."""
    arguments = parse_arguments(argv)
    settings = get_settings()
    # WARNING keeps the model's and the app's INFO lines out of the table.
    configure_logging("WARNING")
    embedder = SentenceTransformerEmbedder.from_settings(settings)
    with connect(settings.database_url, settings.db_connect_timeout_seconds) as connection:
        vector_hits = vector_search(connection, embedder, arguments.query, arguments.candidates)
        keyword_hits = keyword_search(connection, arguments.query, arguments.candidates)
    hybrid_hits = reciprocal_rank_fusion(vector_hits, keyword_hits)

    limit = arguments.limit
    columns = {
        "VECTOR (cosine similarity)": [_scored_cell(hit) for hit in vector_hits[:limit]],
        "KEYWORD (ts_rank_cd)": [_scored_cell(hit) for hit in keyword_hits[:limit]],
        "HYBRID (RRF; rank in v / k)": [_hybrid_cell(hit) for hit in hybrid_hits[:limit]],
    }
    print(f"Query: {arguments.query}\n")
    print(render_columns(columns, _terminal_width()))


def render_columns(columns: dict[str, list[str]], total_width: int) -> str:
    """Lay out ranked cells in side-by-side columns, one row per rank."""
    width = max(MIN_COLUMN_WIDTH, (total_width - len(COLUMN_GAP) * 2) // len(columns))
    lines = [COLUMN_GAP.join(title.ljust(width) for title in columns)]
    lines.append(COLUMN_GAP.join("-" * width for _ in columns))
    for rank, cells in enumerate(zip_longest(*columns.values(), fillvalue=""), start=1):
        wrapped = [_wrap_cell(f"{rank}. {cell}" if cell else "", width) for cell in cells]
        for row in zip(*wrapped, strict=True):
            lines.append(COLUMN_GAP.join(part.ljust(width) for part in row))
        lines.append("")
    return "\n".join(lines)


def _wrap_cell(text: str, width: int) -> list[str]:
    """Wrap a cell to the column width, cut to LINES_PER_CELL lines."""
    wrapped = textwrap.wrap(text, width=width, max_lines=LINES_PER_CELL, placeholder=" ...")
    return wrapped + [""] * (LINES_PER_CELL - len(wrapped))


def _describe(hit: ChunkHit) -> str:
    """Where a chunk comes from and how it starts."""
    return f"[{hit.language}] {hit.heading_path}: {hit.text}"


def _scored_cell(hit: ChunkHit) -> str:
    """A vector or keyword result: the search's own score, then the chunk."""
    return f"{hit.score:.3f} {_describe(hit)}"


def _hybrid_cell(hit: HybridHit) -> str:
    """A fused result: the RRF score, the chunk's rank in each search, then the chunk."""
    ranks = f"v{_rank_label(hit.vector_rank)}/k{_rank_label(hit.keyword_rank)}"
    return f"{hit.rrf_score:.4f} ({ranks}) {_describe(hit.chunk)}"


def _rank_label(rank: int | None) -> str:
    """The rank, or "-" if the search did not find the chunk."""
    return "-" if rank is None else str(rank)


def _terminal_width() -> int:
    """The terminal's width, or 150 when output is not a terminal."""
    return shutil.get_terminal_size(fallback=(150, 40)).columns


if __name__ == "__main__":
    main(sys.argv[1:])
