"""How long something took, for the latency_ms field of the log lines."""

import time


def elapsed_ms(started: float) -> int:
    """Whole milliseconds since `started`, a reading of time.perf_counter()."""
    return round((time.perf_counter() - started) * 1000)
