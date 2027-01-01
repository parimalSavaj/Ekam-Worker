"""Data types of the queue service and the queue router."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol


@dataclass(frozen=True)
class ReceivedMessage:
    body: str
    receipt_handle: str
    # How many times SQS has handed out this message, this time included.
    receive_count: int
    sqs_message_id: str


class IMessageHandler(Protocol):
    """Handles one message type, like a controller handles one route. Raises InvalidMessageError for a body
    that can never be handled; any other exception keeps the message for a later try."""

    def handle(self, body: dict[str, Any]) -> None: ...


class Outcome(StrEnum):
    """What the router did with one message. Returned for logs and tests."""

    HANDLED = "handled"  # the handler finished: the message is deleted
    INVALID = "invalid"  # unreadable body or unknown type: logged and deleted
    ERROR = "error"  # something failed: the message stays and SQS delivers it again after the visibility timeout
