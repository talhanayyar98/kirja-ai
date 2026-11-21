"""Errors raised when the LLM cannot produce a usable answer.

Like intake/errors.py, each error carries a message that is safe to show the user: it
says what went wrong, never what the letter or the model's answer contained. The HTTP
layer decides the status code, so this package stays free of HTTP concerns.
"""


class LlmError(Exception):
    """Base class: the LLM step failed, for a reason the user cannot fix by changing the file."""

    def __init__(self, user_message: str) -> None:
        """Store the message that is shown to the user."""
        super().__init__(user_message)
        self.user_message = user_message


class LlmUnavailableError(LlmError):
    """The request to the provider failed: network, timeout, rate limit or an API error."""


class LlmRefusedError(LlmError):
    """The model declined to answer."""


class InvalidLlmOutputError(LlmError):
    """The model answered, but the answer is unusable (invalid after the retry, or cut off)."""
