"""What the backend knows about the request it is handling: its ID and what it has used.

A context variable, because the code that logs or calls the LLM is many function calls away
from the HTTP layer, and passing a request ID through all of them would tell every one of
them about HTTP. Starlette copies the context into the worker thread that runs an endpoint;
the copy refers to the same RequestUsage, so what the endpoint adds is seen by the middleware.
"""

from contextvars import ContextVar
from dataclasses import dataclass


@dataclass
class RequestUsage:
    """One request's ID and the LLM tokens it has used so far."""

    request_id: str
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


# None outside a request: at startup, in the command-line tools and in most tests.
current_request: ContextVar[RequestUsage | None] = ContextVar("current_request", default=None)


def add_llm_usage(input_tokens: int, output_tokens: int) -> None:
    """Count one LLM call towards the current request, if there is one."""
    request = current_request.get()
    if request is not None:
        request.llm_calls += 1
        request.input_tokens += input_tokens
        request.output_tokens += output_tokens
