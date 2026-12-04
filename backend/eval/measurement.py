"""Measures what one request took, from the same log lines the app writes in production.

The app already logs the token counts of every LLM call, how many extracted items were
verified and how many attempts an answer needed. Reading them from the log means the
evaluation runs the app's code unchanged, with no hooks added for measuring.
"""

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from app.llm.errors import LlmError, LlmUnavailableError

_APP_LOGGER = logging.getLogger("app")

LLM_CALL_MESSAGE = "LLM call finished"


@dataclass
class Measurement:
    """One request: how long it took, and what the app logged meanwhile."""

    seconds: float = 0.0
    log_records: list[logging.LogRecord] = field(default_factory=list)
    # The request ended in an error that a user would have seen too.
    failed: bool = False

    def logged(self, message: str) -> list[dict[str, Any]]:
        """The fields of every log line with this message."""
        return [vars(record) for record in self.log_records if record.getMessage() == message]

    @property
    def input_tokens(self) -> int:
        """Tokens sent to the LLM, over all calls of the request."""
        return sum(call["input_tokens"] for call in self.logged(LLM_CALL_MESSAGE))

    @property
    def output_tokens(self) -> int:
        """Tokens the LLM wrote, over all calls of the request."""
        return sum(call["output_tokens"] for call in self.logged(LLM_CALL_MESSAGE))


class _Collector(logging.Handler):
    """Appends every log record to a list."""

    def __init__(self, records: list[logging.LogRecord]) -> None:
        super().__init__(logging.INFO)
        self._records = records

    def emit(self, record: logging.LogRecord) -> None:
        """Keep the record."""
        self._records.append(record)


@contextmanager
def measure() -> Iterator[Measurement]:
    """Measure the request made inside the `with` block.

    An answer the LLM got wrong or refused to give is a result, so it is recorded as a
    failed request. An unreachable LLM says nothing about the system's quality: that error
    is passed on, and ends the run.
    """
    measurement = Measurement()
    collector = _Collector(measurement.log_records)
    previous_level = _APP_LOGGER.level
    _APP_LOGGER.addHandler(collector)
    _APP_LOGGER.setLevel(logging.INFO)
    started = time.perf_counter()
    try:
        yield measurement
    except LlmUnavailableError:
        raise
    except LlmError:
        measurement.failed = True
    finally:
        measurement.seconds = time.perf_counter() - started
        _APP_LOGGER.removeHandler(collector)
        _APP_LOGGER.setLevel(previous_level)
