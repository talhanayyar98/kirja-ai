"""Tests for turning guidance-page HTML into a title and sections.

The HTML is hand-written and fictional, but shaped like the real sites: InfoFinland puts
navigation and a hidden duplicate title inside <main>, vero.fi has hidden labels and
feedback boxes there.
"""

import pytest

from app.knowledge.cleaner import CleaningError, clean_html, normalize_text
from tests.knowledge_fakes import page_html


def clean(html: str, remove: tuple[str, ...] = ()) -> list[tuple[tuple[str, ...], list[str]]]:
    page = clean_html(html, "main", remove)
    return [(section.heading_path, list(section.paragraphs)) for section in page.sections]


def test_sections_follow_the_heading_structure() -> None:
    html = page_html(
        "Tax card",
        "<p>Intro.</p>"
        "<h2>Applying</h2><p>Apply online.</p>"
        "<h3>Documents</h3><p>Bring a passport.</p>"
        "<h2>Several employers</h2><p>One card is enough.</p>",
    )

    assert clean(html) == [
        (("Tax card",), ["Intro."]),
        (("Tax card", "Applying"), ["Apply online."]),
        (("Tax card", "Applying", "Documents"), ["Bring a passport."]),
        (("Tax card", "Several employers"), ["One card is enough."]),
    ]


def test_title_is_the_first_h1_and_is_not_repeated_in_the_path() -> None:
    page = clean_html(page_html("Tax card", "<p>Intro.</p>"), "main", ())

    assert page.title == "Tax card"
    assert page.sections[0].heading_path == ("Tax card",)


def test_title_falls_back_to_the_title_element() -> None:
    html = (
        "<html><head><title>Back taxes</title></head><body><main><p>Pay.</p></main></body></html>"
    )

    page = clean_html(html, "main", ())

    assert page.title == "Back taxes"
    assert page.sections[0].heading_path == ("Back taxes",)


def test_navigation_scripts_and_forms_are_removed() -> None:
    html = page_html(
        "Tax card",
        "<nav><ul><li>Home</li><li>Taxation</li></ul></nav>"
        "<script>var tracking = 1;</script><style>p {}</style>"
        "<form><label>Search</label><button>Go</button></form>"
        "<p>Real text.</p>",
    )

    assert clean(html) == [(("Tax card",), ["Real text."])]


def test_site_specific_selectors_are_removed() -> None:
    html = page_html(
        "Tax decision",
        "<p class='sr-only'>Attention section starts</p>"
        "<p>You will receive a new tax decision.</p>"
        "<div class='sdg-feedback'><p>Give feedback</p></div>",
    )

    assert clean(html, remove=(".sr-only", ".sdg-feedback")) == [
        (("Tax decision",), ["You will receive a new tax decision."])
    ]


def test_hidden_duplicate_title_can_be_removed_before_the_title_is_read() -> None:
    html = (
        "<html><body><main><h1 class='if-screenreader-only'>Site - Tax card</h1>"
        "<h1>Tax card</h1><p>Text.</p></main></body></html>"
    )

    page = clean_html(html, "main", (".if-screenreader-only",))

    assert page.title == "Tax card"


def test_remove_selectors_are_applied_in_the_order_listed() -> None:
    # Traficom's table of contents: a heading directly followed by the list. The heading's
    # selector refers to the list, so it only matches while the list is still there.
    html = page_html(
        "Vehicle tax",
        "<h2>On this page</h2><ul class='toc'><li>Paying</li></ul><p>Pay in My e-Services.</p>",
    )

    assert clean(html, remove=("h2:has(+ ul.toc)", "ul.toc")) == [
        (("Vehicle tax",), ["Pay in My e-Services."])
    ]
    assert clean(html, remove=("ul.toc", "h2:has(+ ul.toc)")) == [
        (("Vehicle tax", "On this page"), ["Pay in My e-Services."])
    ]


def test_text_outside_the_content_element_is_ignored() -> None:
    page = clean_html(page_html("Tax card", "<p>Inside.</p>"), "main", ())

    all_text = [paragraph for section in page.sections for paragraph in section.paragraphs]
    assert all_text == ["Inside."]


def test_inline_elements_join_the_surrounding_paragraph() -> None:
    html = page_html("Tax card", "<p>Read the page <a href='/x'>Registering</a>.</p>")

    assert clean(html) == [(("Tax card",), ["Read the page Registering."])]


def test_nested_list_items_are_not_duplicated() -> None:
    html = page_html(
        "Tax card",
        "<ul><li>by phone<ul><li>Finnish 029 000</li><li>English 029 050</li></ul></li></ul>",
    )

    assert clean(html) == [(("Tax card",), ["by phone", "Finnish 029 000", "English 029 050"])]


def test_text_directly_inside_a_div_becomes_a_paragraph() -> None:
    html = page_html("Tax card", "<div>Loose text <strong>with bold</strong></div><p>Next.</p>")

    assert clean(html) == [(("Tax card",), ["Loose text with bold", "Next."])]


def test_table_rows_become_paragraphs_with_separated_cells() -> None:
    html = page_html(
        "Due dates",
        "<table><tr><th>Month</th><th>First</th><th>Second</th></tr>"
        "<tr><td>July</td><td>1.8.</td><td>1.9.</td></tr></table>",
    )

    assert clean(html) == [(("Due dates",), ["Month | First | Second", "July | 1.8. | 1.9."])]


def test_comments_are_not_text() -> None:
    html = page_html("Tax card", "<p>Visible<!-- hidden note --> text.</p>")

    assert clean(html) == [(("Tax card",), ["Visible text."])]


def test_headings_without_text_below_them_produce_no_section() -> None:
    html = page_html("Tax card", "<h2>Empty</h2><h2>Full</h2><p>Text.</p>")

    assert clean(html) == [(("Tax card", "Full"), ["Text."])]


def test_missing_content_element_is_an_error() -> None:
    html = page_html("Tax card", "<p>Text.</p>", content_tag="article")

    with pytest.raises(CleaningError, match="No element matches"):
        clean_html(html, "main", ())


def test_content_element_without_text_is_an_error() -> None:
    with pytest.raises(CleaningError, match="No text found"):
        clean_html(page_html("Tax card", ""), "main", ())


def test_normalize_text_collapses_whitespace_and_drops_invisible_characters() -> None:
    assert normalize_text("  vero\u00adkortti \n\t on\u00a0 voimassa\u200b ") == (
        "verokortti on voimassa"
    )
