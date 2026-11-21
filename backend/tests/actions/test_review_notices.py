"""Tests for the notice that marks a reply draft as an AI draft to review."""

from typing import get_args

from app.actions.review_notices import REVIEW_NOTICES
from app.schemas.letter import OutputLanguage


def test_every_output_language_has_a_review_notice() -> None:
    assert set(REVIEW_NOTICES) == set(get_args(OutputLanguage))


def test_every_notice_is_a_complete_text() -> None:
    for notice in REVIEW_NOTICES.values():
        assert notice.strip() == notice
        assert len(notice) > 80
