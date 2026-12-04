"""Tests for reading measurements from the app's log lines."""

import logging

from eval.measurement import LLM_CALL_MESSAGE, measure


def test_tokens_are_summed_over_all_llm_calls_of_a_request() -> None:
    logger = logging.getLogger("app.some_module")
    with measure() as request:
        logger.info(LLM_CALL_MESSAGE, extra={"input_tokens": 100, "output_tokens": 10})
        logger.info("Something else")
        logger.info(LLM_CALL_MESSAGE, extra={"input_tokens": 50, "output_tokens": 5})
    logger.info(LLM_CALL_MESSAGE, extra={"input_tokens": 999, "output_tokens": 999})

    assert request.input_tokens == 150
    assert request.output_tokens == 15
    assert request.seconds > 0
    assert not request.failed
