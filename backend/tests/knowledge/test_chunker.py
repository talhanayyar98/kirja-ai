"""Tests for heading-aware chunking with overlap."""

from itertools import pairwise

from app.knowledge.chunker import chunk_page, chunk_section
from app.knowledge.cleaner import CleanPage, Section

TARGET = 100
OVERLAP = 40


def sentences(count: int, prefix: str = "Sentence") -> str:
    """Numbered sentences of 15-16 characters each, e.g. 'Sentence 7 ends.'"""
    return " ".join(f"{prefix} {number} ends." for number in range(1, count + 1))


def section(*paragraphs: str, path: tuple[str, ...] = ("Title",)) -> Section:
    return Section(heading_path=path, paragraphs=paragraphs)


def test_short_section_is_one_chunk_with_paragraphs_on_separate_lines() -> None:
    chunks = chunk_section(section("First paragraph.", "Second one."), TARGET, OVERLAP)

    assert chunks == ["First paragraph.\nSecond one."]


def test_long_section_is_split_into_chunks_within_the_target() -> None:
    chunks = chunk_section(section(sentences(20)), TARGET, OVERLAP)

    assert len(chunks) > 1
    assert all(len(chunk) <= TARGET for chunk in chunks)


def test_every_sentence_appears_in_some_chunk() -> None:
    text = sentences(20)

    chunks = chunk_section(section(text), TARGET, OVERLAP)

    for number in range(1, 21):
        assert any(f"Sentence {number} ends." in chunk for chunk in chunks)


def test_next_chunk_repeats_whole_sentences_from_the_previous_one_within_the_overlap() -> None:
    chunks = chunk_section(section(sentences(30)), TARGET, OVERLAP)

    for previous, following in pairwise(chunks):
        shared = _shared_boundary(previous, following)
        assert 0 < len(shared) <= OVERLAP
        assert shared.startswith("Sentence ") and shared.endswith(" ends.")


def test_zero_overlap_repeats_nothing() -> None:
    chunks = chunk_section(section(sentences(20)), TARGET, overlap_chars=0)

    joined = " ".join(chunks)
    assert joined == sentences(20)


def test_sentence_longer_than_the_target_is_split_between_words() -> None:
    long_sentence = " ".join(["word"] * 60) + "."  # 300 characters, no sentence end inside

    chunks = chunk_section(section(long_sentence), TARGET, OVERLAP)

    assert all(len(chunk) <= TARGET for chunk in chunks)
    assert all(not chunk.startswith(" ") and not chunk.endswith(" ") for chunk in chunks)


def test_dates_and_abbreviations_do_not_end_a_sentence() -> None:
    text = "Maksa 15.3.2027 mennessä esim. verkkopankissa. " + sentences(10, "Lause")

    chunks = chunk_section(section(text), TARGET, OVERLAP)

    assert chunks[0].startswith("Maksa 15.3.2027 mennessä esim. verkkopankissa.")


def test_chunks_never_cross_headings_and_carry_their_heading_path() -> None:
    page = CleanPage(
        title="Tax card",
        sections=(
            section("About the card.", path=("Tax card",)),
            section("Apply online.", path=("Tax card", "Applying")),
        ),
    )

    chunks = chunk_page(page, TARGET, OVERLAP)

    assert [(chunk.position, chunk.heading_path, chunk.text) for chunk in chunks] == [
        (0, "Tax card", "About the card."),
        (1, "Tax card > Applying", "Apply online."),
    ]


def test_positions_count_across_the_whole_page() -> None:
    page = CleanPage(
        title="T",
        sections=(section(sentences(20), path=("T",)), section("Last.", path=("T", "End"))),
    )

    chunks = chunk_page(page, TARGET, OVERLAP)

    assert [chunk.position for chunk in chunks] == list(range(len(chunks)))
    assert chunks[-1].text == "Last."


def _shared_boundary(previous: str, following: str) -> str:
    """The longest end of `previous` that `following` starts with."""
    for start in range(len(previous)):
        candidate = previous[start:]
        if following.startswith(candidate):
            return candidate
    return ""
