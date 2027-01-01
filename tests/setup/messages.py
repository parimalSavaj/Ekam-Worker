"""Message bodies, as the server sends them, and a helper to receive one."""

from typing import Any

from ekam_worker.shared.services.queue.queue_service_interface import IQueueService
from ekam_worker.shared.services.queue.queue_types import ReceivedMessage


def process_source(source_id: str, message_id: str = "m-1", stage: str = "extract") -> dict[str, Any]:
    """The body the server sends after saving a source."""
    return {"messageId": message_id, "type": "process-source", "payload": {"sourceId": source_id, "stage": stage}}


def receive_one(queue: IQueueService) -> ReceivedMessage:
    [message] = queue.receive(max_messages=1, wait_seconds=1, visibility_seconds=2)
    return message
