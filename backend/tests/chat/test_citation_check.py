"""Tests for citation validation: every marker must map to a provided source."""

import pytest

from app.chat.citation_check import check_citations, remove_citation_markers

# A letter of three lines and two guidance passages.
AVAILABLE = frozenset({"L1", "L2", "L3", "1", "2"})


def test_valid_citations_are_listed_once_in_order_of_first_citation() -> None:
    answer = "Pay 412,50 euros [L2] by 15.3.2027 [L3][1]. Late payment adds interest [1]."

    check = check_citations(answer, AVAILABLE)

    assert check.is_valid
    assert check.cited_ids == ("L2", "L3", "1")
    assert check.problems == ()


def test_a_guidance_number_that_was_not_provided_is_a_problem() -> None:
    check = check_citations("You can pay in instalments [7].", AVAILABLE)

    assert not check.is_valid
    assert check.problems == ("[7] is not one of the sources you were given.",)


def test_a_letter_line_that_does_not_exist_is_a_problem() -> None:
    check = check_citations("The deadline is in the letter [L9].", AVAILABLE)

    assert check.problems == ("[L9] is not one of the sources you were given.",)


def test_one_invalid_citation_makes_the_whole_answer_invalid() -> None:
    check = check_citations("Pay by 15.3.2027 [L3]. Interest is 7 % [5].", AVAILABLE)

    assert not check.is_valid
    assert check.cited_ids == ("L3",)


@pytest.mark.parametrize("token", ["[L]", "[1, 2]", "[1-2]", "[L2,L3]", "[L2; 1]"])
def test_citations_in_the_wrong_form_are_problems(token: str) -> None:
    check = check_citations(f"Pay by the due date {token}.", AVAILABLE)

    assert not check.is_valid
    assert "is not a valid citation" in check.problems[0]


def test_an_answer_without_citations_is_invalid() -> None:
    check = check_citations("You should pay soon.", AVAILABLE)

    assert check.problems == ("The answer cites no source; every claim needs a citation.",)


def test_an_empty_answer_is_invalid() -> None:
    assert not check_citations("", AVAILABLE).is_valid


def test_redaction_placeholders_are_not_citations() -> None:
    answer = "The letter is addressed to [NAME_1] at [ADDRESS_1] [L1]."

    check = check_citations(answer, AVAILABLE)

    assert check.is_valid
    assert check.cited_ids == ("L1",)


def test_a_placeholder_alone_does_not_count_as_a_citation() -> None:
    assert not check_citations("Pay to account [IBAN_1].", AVAILABLE).is_valid


def test_other_bracketed_text_is_ignored() -> None:
    check = check_citations('The letter says "maksamatta [sic]" [L2].', AVAILABLE)

    assert check.is_valid


def test_the_same_problem_is_reported_once() -> None:
    check = check_citations("A [7]. B [7].", AVAILABLE)

    assert check.problems == ("[7] is not one of the sources you were given.",)


def test_remove_citation_markers_keeps_placeholders_and_tidies_spacing() -> None:
    text = "Pay [IBAN_1] by 15.3.2027 [L3][1]. Ask [NAME_1] [2] if unsure [1, 2]."

    assert remove_citation_markers(text) == "Pay [IBAN_1] by 15.3.2027. Ask [NAME_1] if unsure."
