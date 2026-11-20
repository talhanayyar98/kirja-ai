"""Structured JSON logging for the backend.

Why JSON: one log line is one machine-parseable object, so later phases can attach request
IDs, latency and token counts as fields, and tests can assert on log content (Phase 2
verifies that no raw personal data ever reaches the logs).
"""

import json
import logging
import sys
from datetime import UTC, datetime

# Attributes every LogRecord has by default. Anything else on a record was passed via
# `extra=` and is emitted as its own JSON field.
_STANDARD_RECORD_ATTRIBUTES = frozenset(vars(logging.makeLogRecord({}))) | {
    "message",
    "asctime",
    # uvicorn adds an ANSI-coloured copy of its messages; it would duplicate "message".
    "color_message",
}

_UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")


class JsonFormatter(logging.Formatter):
    """Render each log record as a single JSON object on one line."""

    def format(self, record: logging.LogRecord) -> str:
        """Build the JSON line for one record."""
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        payload.update(_extra_fields(record))
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        # ensure_ascii=False keeps Finnish characters (ä, ö) readable in the logs.
        return json.dumps(payload, default=str, ensure_ascii=False)


def _extra_fields(record: logging.LogRecord) -> dict[str, object]:
    """Return the fields that were attached to a record via `extra=`."""
    return {
        key: value for key, value in vars(record).items() if key not in _STANDARD_RECORD_ATTRIBUTES
    }


def configure_logging(level: str) -> None:
    """Send all logs, including uvicorn's, to stdout as JSON at the given level."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root_logger = logging.getLogger()
    root_logger.handlers = [handler]
    root_logger.setLevel(level)

    # uvicorn installs its own plain-text handlers before it imports the app. Removing
    # them and letting the records propagate to the root logger gives every line the
    # same JSON format.
    for logger_name in _UVICORN_LOGGERS:
        uvicorn_logger = logging.getLogger(logger_name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True
