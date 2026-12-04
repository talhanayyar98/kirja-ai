"""Structured JSON logging for the backend.

Why JSON: one log line is one machine-parseable object, so latency, token counts and other
measurements are fields, and tests can assert on log content (such as that no raw personal
data ever reaches the logs). Every line written while a request is handled carries its ID.
"""

import json
import logging
import sys
from datetime import UTC, datetime

from app.request_context import current_request

# Attributes every LogRecord has by default. Anything else on a record was passed via
# `extra=` and is emitted as its own JSON field.
_STANDARD_RECORD_ATTRIBUTES = frozenset(vars(logging.makeLogRecord({}))) | {
    "message",
    "asctime",
    # uvicorn adds an ANSI-coloured copy of its messages; it would duplicate "message".
    "color_message",
}

_UVICORN_LOGGERS = ("uvicorn", "uvicorn.error")

# Writes the client's IP address, which is personal data, on every line. api/request_log.py
# logs the same requests without it, so this logger is silenced.
_UVICORN_ACCESS_LOGGER = "uvicorn.access"

# The Anthropic SDK logs every request's full options, including the message bodies (the
# letter text), at DEBUG level (checked in anthropic 2.12.0, _base_client.py). Its logger
# is therefore never allowed below INFO, whatever LOG_LEVEL says.
_SDK_LOGGER = "anthropic"
_SDK_MINIMUM_LEVEL = logging.INFO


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
        request = current_request.get()
        if request is not None:
            payload["request_id"] = request.request_id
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

    # uvicorn checks whether this logger has any handler, its own or inherited, and writes
    # no access lines if it has none.
    access_logger = logging.getLogger(_UVICORN_ACCESS_LOGGER)
    access_logger.handlers = []
    access_logger.propagate = False

    # Set explicitly (not left to inherit the root level), which also overrides the
    # SDK's own ANTHROPIC_LOG environment variable: this runs after the SDK is imported.
    requested_level = logging.getLevelNamesMapping()[level]
    logging.getLogger(_SDK_LOGGER).setLevel(max(requested_level, _SDK_MINIMUM_LEVEL))
