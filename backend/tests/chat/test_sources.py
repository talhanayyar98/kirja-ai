"""Tests for numbering the chat's sources and turning cited IDs into citations."""

from app.chat.sources import ChatSources, letter_lines
from app.schemas.chat import GuidanceCitation, LetterCitation
from tests.chat_fakes import FAKE_LICENCE, FAKE_LICENCES, FETCHED_AT, guidance_hit

# A text-layer PDF has no blank lines; OCR text has them. Both number the same way.
PDF_TEXT = "Verohallinto\nMAKSUMUISTUTUS\nMaksa summa viimeistään 15.3.2027."
OCR_TEXT = "Verohallinto\n\nMAKSUMUISTUTUS\n\n  Maksa summa viimeistään 15.3.2027.  \n"


def test_letter_lines_are_the_non_empty_lines_without_surrounding_whitespace() -> None:
    expected = ["Verohallinto", "MAKSUMUISTUTUS", "Maksa summa viimeistään 15.3.2027."]

    assert letter_lines(PDF_TEXT) == expected
    assert letter_lines(OCR_TEXT) == expected


def test_ids_cover_every_letter_line_and_every_guidance_chunk() -> None:
    sources = ChatSources.build(PDF_TEXT, [guidance_hit(1, 0.9), guidance_hit(2, 0.85)], {})

    assert sources.ids == frozenset({"L1", "L2", "L3", "1", "2"})
    assert not sources.is_empty


def test_no_letter_text_and_no_guidance_is_empty() -> None:
    sources = ChatSources.build("  \n\n ", [], {})

    assert sources.is_empty
    assert sources.ids == frozenset()


def test_the_prompt_shows_each_letter_line_with_its_id() -> None:
    sources = ChatSources.build(OCR_TEXT, [], {})

    assert sources.letter_prompt_block() == (
        "[L1] Verohallinto\n[L2] MAKSUMUISTUTUS\n[L3] Maksa summa viimeistään 15.3.2027."
    )


def test_the_prompt_shows_each_guidance_chunk_with_its_id_and_origin() -> None:
    sources = ChatSources.build("", [guidance_hit(5, 0.9, "Pay in MyTax.")], FAKE_LICENCES)

    block = sources.guidance_prompt_block()

    assert block.startswith('<source id="1">\nOrganisation: Verohallinto')
    assert "Section: How to pay a back tax > Section 5\n" in block
    assert "Text: Pay in MyTax.\n</source>" in block


def test_the_prompt_says_when_there_is_no_guidance_or_no_letter_text() -> None:
    sources = ChatSources.build("", [], {})

    assert sources.letter_prompt_block() == "(No text could be read from the letter.)"
    assert sources.guidance_prompt_block() == (
        "(No guidance passage was relevant enough to this question.)"
    )


def test_citations_are_built_from_the_cited_sources_in_the_order_given() -> None:
    sources = ChatSources.build(PDF_TEXT, [guidance_hit(7, 0.9, "Pay in MyTax.")], FAKE_LICENCES)

    citations = sources.citations(("L3", "1"))

    assert citations == [
        LetterCitation(id="L3", line_number=3, text="Maksa summa viimeistään 15.3.2027."),
        GuidanceCitation(
            id="1",
            url="https://www.vero.fi/en/fake-page-7",
            organisation="Verohallinto (Finnish Tax Administration)",
            title="How to pay a back tax",
            heading_path="How to pay a back tax > Section 7",
            text="Pay in MyTax.",
            licence=FAKE_LICENCE,
            fetched_at=FETCHED_AT,
        ),
    ]


def test_a_guidance_citation_without_a_known_licence_has_none() -> None:
    sources = ChatSources.build("", [guidance_hit(1, 0.9)], licences={})

    [citation] = sources.citations(("1",))

    assert isinstance(citation, GuidanceCitation)
    assert citation.licence is None
