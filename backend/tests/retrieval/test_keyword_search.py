"""Tests for turning a question into an OR full-text query."""

from app.retrieval.keyword_search import or_query


def test_words_are_joined_with_or() -> None:
    assert or_query("When is the due date?") == "When or is or the or due or date"


def test_finnish_letters_and_hyphenated_compounds_are_kept() -> None:
    assert or_query("Miten tilaan e-laskun jäännösverolle?") == (
        "Miten or tilaan or e-laskun or jäännösverolle"
    )


def test_characters_with_a_meaning_in_websearch_syntax_are_dropped() -> None:
    # Quotes would start a phrase and a leading minus would mean NOT.
    assert or_query('"tax card" -refund') == "tax or card or refund"


def test_the_word_or_itself_is_dropped() -> None:
    assert or_query("tax card or tax return") == "tax or card or tax or return"


def test_question_without_words_gives_an_empty_query() -> None:
    assert or_query("?! ...") == ""
