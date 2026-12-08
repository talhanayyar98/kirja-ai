"""Reads prompt templates from app/llm/prompts/.

Prompts live in files rather than inline strings so they can be reviewed and diffed on
their own (see prompts/README.md). Placeholders use string.Template's `$name` syntax:
values are inserted as they are, so a `$` inside a letter is never treated as a
placeholder.
"""

from collections.abc import Iterable
from functools import cache
from pathlib import Path
from string import Template

PROMPTS_DIR = Path(__file__).parent / "prompts"


@cache
def load_prompt(file_name: str) -> str:
    """The text of one prompt file. Cached: the files do not change while the app runs."""
    return (PROMPTS_DIR / file_name).read_text(encoding="utf-8")


def render_prompt(file_name: str, **values: str) -> str:
    """A prompt file with its `$name` placeholders filled in. A missing value raises."""
    return Template(load_prompt(file_name)).substitute(values)


def bullet_list(items: Iterable[str]) -> str:
    """Items as a Markdown list, one "- item" per line, for a prompt's $placeholder."""
    return "\n".join(f"- {item}" for item in items)
