"""Tests for the JSON log format."""

import json
import logging

import pytest

from app.logging_setup import configure_logging


def _last_log_line(capsys: pytest.CaptureFixture[str]) -> dict[str, object]:
    lines = [line for line in capsys.readouterr().out.splitlines() if line]
    parsed: dict[str, object] = json.loads(lines[-1])
    return parsed


def test_log_line_is_json_with_standard_and_extra_fields(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("INFO")

    logging.getLogger("kirje.test").info("Letter received", extra={"request_id": "req-123"})

    line = _last_log_line(capsys)
    assert line["message"] == "Letter received"
    assert line["level"] == "INFO"
    assert line["logger"] == "kirje.test"
    assert line["request_id"] == "req-123"
    assert "timestamp" in line


def test_exception_traceback_is_included(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")

    try:
        raise RuntimeError("boom")
    except RuntimeError:
        logging.getLogger("kirje.test").exception("Something failed")

    line = _last_log_line(capsys)
    assert "RuntimeError: boom" in str(line["exception"])


def test_messages_below_the_configured_level_are_dropped(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("WARNING")

    logging.getLogger("kirje.test").info("Too quiet to show")

    assert capsys.readouterr().out == ""
