"""Errors raised while turning an upload into text.

Each error carries a message that is safe to show the user: it describes the problem
with the file, never the file's contents. The HTTP layer (api/letters.py) decides which
status code each error maps to, so this package stays free of HTTP concerns.
"""


class IntakeError(Exception):
    """Base class: the upload cannot be turned into text, for a reason the user can fix."""

    def __init__(self, user_message: str) -> None:
        """Store the message that is shown to the user."""
        super().__init__(user_message)
        self.user_message = user_message


class FileTooLargeError(IntakeError):
    """The file is bigger than the configured limit."""


class UnsupportedFileTypeError(IntakeError):
    """The file's content is not a PDF, PNG or JPEG."""


class UnreadableFileError(IntakeError):
    """The file claims a supported type but cannot be opened (empty, damaged, encrypted)."""


class TooManyPagesError(IntakeError):
    """The PDF has more pages than the configured limit."""


class OcrTimeoutError(IntakeError):
    """Tesseract did not finish within the configured time."""
