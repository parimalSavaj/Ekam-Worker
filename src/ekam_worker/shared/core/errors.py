"""Errors that tell the queue router what to do with a message."""


class InvalidMessageError(Exception):
    """The message can never be handled (its body does not match the expected format). The router logs it
    and deletes the message. Any other exception keeps the message, so SQS delivers it again later."""
