"""Turns a guidance page's HTML into its title and a list of sections of plain text.

Why this shape: chunking (chunker.py) splits by heading, so the cleaner keeps the heading
structure and nothing else. Each section is the text under one heading, with the full path
of headings above it, so a chunk can always say where in the page it came from.

How it works, and the decisions in it:
- Only the element matching the site's `content_selector` is read (ADR-024). Navigation,
  scripts, forms and media inside it are always removed, plus the site's own
  `remove_selectors`. A page where the selector matches nothing is an error, not an empty
  page: it means the site's layout changed and the selector needs updating.
- The title is the page's first <h1>, or <title> if it has none. It is the root of every
  heading path, and the <h1> is not repeated below it.
- Text is collected in document order. Every block element (p, li, div, ...) starts a new
  paragraph, and a table row becomes one paragraph with its cells separated by " | ".
- Whitespace is collapsed, and invisible characters (soft hyphens, zero-width spaces) are
  removed, so the same visible text always gives the same stored text and content hash.
"""

from dataclasses import dataclass

from bs4 import BeautifulSoup, Tag
from bs4.element import NavigableString, PreformattedString

# Removed from every page: they hold no guidance text.
ALWAYS_REMOVED = (
    "script",
    "style",
    "noscript",
    "template",
    "nav",
    "form",
    "button",
    "svg",
    "img",
    "picture",
    "video",
    "audio",
    "iframe",
    "canvas",
)

HEADING_LEVELS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}

# Elements that start a new paragraph. Anything else (a, strong, span, ...) is inline: its
# text joins the paragraph around it.
BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "aside",
        "blockquote",
        "dd",
        "details",
        "div",
        "dl",
        "dt",
        "fieldset",
        "figcaption",
        "figure",
        "footer",
        "header",
        "li",
        "main",
        "ol",
        "p",
        "pre",
        "section",
        "summary",
        "table",
        "tbody",
        "tfoot",
        "thead",
        "ul",
    }
)

TABLE_CELL_SEPARATOR = " | "

# Characters that are invisible on the page but would change the stored text and its hash.
_INVISIBLE_CHARACTERS = {ord("­"): None, ord("​"): None, ord("﻿"): None}


class CleaningError(Exception):
    """The page could not be turned into text."""


@dataclass(frozen=True)
class Section:
    """The text under one heading. heading_path starts with the page title."""

    heading_path: tuple[str, ...]
    paragraphs: tuple[str, ...]


@dataclass(frozen=True)
class CleanPage:
    """A page reduced to its title and its sections, in page order."""

    title: str
    sections: tuple[Section, ...]


def clean_html(html: str, content_selector: str, remove_selectors: tuple[str, ...]) -> CleanPage:
    """Extract the title and sections from a page. Raises CleaningError if nothing is found."""
    soup = BeautifulSoup(html, "html.parser")
    content = soup.select_one(content_selector)
    if content is None:
        raise CleaningError(f"No element matches the content selector {content_selector!r}")

    for selector in (*ALWAYS_REMOVED, *remove_selectors):
        for element in content.select(selector):
            element.decompose()

    title = _page_title(soup, content)
    builder = _SectionBuilder(title)
    builder.walk(content)
    sections = builder.finish()
    if not sections:
        raise CleaningError(f"No text found inside {content_selector!r}")
    return CleanPage(title=title, sections=sections)


def normalize_text(text: str) -> str:
    """Collapse all whitespace to single spaces and drop invisible characters."""
    return " ".join(text.translate(_INVISIBLE_CHARACTERS).split())


def _page_title(soup: BeautifulSoup, content: Tag) -> str:
    """The first <h1> in the content, else the document's <title>."""
    heading = content.find("h1")
    if heading is not None:
        title = normalize_text(heading.get_text())
        if title:
            return title
    if soup.title is not None:
        title = normalize_text(soup.title.get_text())
        if title:
            return title
    raise CleaningError("The page has neither an <h1> nor a <title>")


class _SectionBuilder:
    """Walks the content element and groups its text into sections by heading."""

    def __init__(self, title: str) -> None:
        """Start with no open subheadings and no text."""
        self._title = title
        # (level, text) of the open subheadings, outermost first.
        self._headings: list[tuple[int, str]] = []
        self._paragraphs: list[str] = []
        # Text of the paragraph being read, in pieces; inline elements add to it.
        self._inline_text: list[str] = []
        self._sections: list[Section] = []
        self._seen_title_heading = False

    def walk(self, element: Tag) -> None:
        """Visit the children of `element` in document order."""
        for child in element.children:
            if isinstance(child, PreformattedString):
                # Comments, CDATA, doctype: not visible text.
                continue
            if isinstance(child, NavigableString):
                self._inline_text.append(str(child))
            elif isinstance(child, Tag):
                self._visit_tag(child)

    def finish(self) -> tuple[Section, ...]:
        """Close the last section and return all sections that have text."""
        self._close_section()
        return tuple(self._sections)

    def _visit_tag(self, tag: Tag) -> None:
        """Handle one element according to its kind: heading, table row, block or inline."""
        if tag.name in HEADING_LEVELS:
            self._start_heading(HEADING_LEVELS[tag.name], normalize_text(tag.get_text()))
        elif tag.name == "tr":
            self._end_paragraph()
            self._add_paragraph(_table_row_text(tag))
        elif tag.name == "br":
            self._inline_text.append(" ")
        elif tag.name in BLOCK_TAGS:
            self._end_paragraph()
            self.walk(tag)
            self._end_paragraph()
        else:
            # Inline elements are walked too, because one may still contain a block
            # (a link wrapping a whole card, for example).
            self.walk(tag)

    def _start_heading(self, level: int, text: str) -> None:
        """A heading closes the current section and opens a new one below it."""
        self._close_section()
        if level == 1 and not self._seen_title_heading:
            # The first h1 is the page title, which is already the root of every path.
            self._seen_title_heading = True
            return
        if not text:
            return
        while self._headings and self._headings[-1][0] >= level:
            self._headings.pop()
        self._headings.append((level, text))

    def _end_paragraph(self) -> None:
        """Turn the collected inline text into a paragraph, if there is any."""
        self._add_paragraph(normalize_text("".join(self._inline_text)))
        self._inline_text.clear()

    def _add_paragraph(self, text: str) -> None:
        """Keep a paragraph unless it is empty."""
        if text:
            self._paragraphs.append(text)

    def _close_section(self) -> None:
        """Store the paragraphs collected under the current heading as a section."""
        self._end_paragraph()
        if self._paragraphs:
            path = (self._title, *(text for _, text in self._headings))
            self._sections.append(Section(heading_path=path, paragraphs=tuple(self._paragraphs)))
        self._paragraphs = []


def _table_row_text(row: Tag) -> str:
    """One table row as 'cell | cell | cell'."""
    cells = [normalize_text(cell.get_text(" ")) for cell in row.find_all(["th", "td"])]
    return TABLE_CELL_SEPARATOR.join(cell for cell in cells if cell)
