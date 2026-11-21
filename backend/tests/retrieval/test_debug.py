"""Tests for the debug CLI's side-by-side layout."""

from app.retrieval.debug import parse_arguments, render_columns


def test_columns_are_laid_out_side_by_side_with_ranks() -> None:
    output = render_columns(
        {"VECTOR": ["0.900 first vector hit"], "KEYWORD": ["1.200 first keyword hit", "0.4 x"]},
        total_width=80,
    )

    lines = output.splitlines()
    assert lines[0].startswith("VECTOR")
    assert "KEYWORD" in lines[0]
    assert "1. 0.900 first vector hit" in lines[2]
    assert "1. 1.200 first keyword hit" in lines[2]
    # Rank 2 exists only in the keyword column; the vector column stays blank.
    rank_two = next(line for line in lines if "2. 0.4 x" in line)
    assert rank_two.startswith(" ")


def test_long_cells_are_wrapped_and_cut_to_the_column() -> None:
    output = render_columns({"A": ["word " * 200], "B": ["short"]}, total_width=70)

    assert all(len(line) <= 70 for line in output.splitlines())
    assert "..." in output


def test_arguments_have_defaults() -> None:
    arguments = parse_arguments(["Milloin jäännösvero maksetaan?"])

    assert arguments.query == "Milloin jäännösvero maksetaan?"
    assert (arguments.limit, arguments.candidates) == (5, 20)
