"""The base class of every error whose message the API may show to the user."""


class UserFacingError(Exception):
    """An error with a message that is safe to show the user.

    The message says what went wrong, never what the letter or the model's answer
    contained. The HTTP layer decides the status code for each subclass.
    """

    def __init__(self, user_message: str) -> None:
        """Store the message that is shown to the user."""
        super().__init__(user_message)
        self.user_message = user_message
