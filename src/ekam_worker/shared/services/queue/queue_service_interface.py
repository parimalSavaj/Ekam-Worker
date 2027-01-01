"""What the worker needs from the queue. Swapping the broker later means a new implementation of this."""

from typing import Protocol

from ekam_worker.shared.services.queue.queue_types import ReceivedMessage


class IQueueService(Protocol):
    def receive(self, max_messages: int, wait_seconds: int, visibility_seconds: int) -> list[ReceivedMessage]:
        """Waits up to wait_seconds for messages (long polling). Each one stays hidden from other workers
        for visibility_seconds."""
        ...

    def delete(self, receipt_handle: str) -> None: ...

    def check_available(self) -> None:
        """Raises if the queue cannot be reached."""
        ...
